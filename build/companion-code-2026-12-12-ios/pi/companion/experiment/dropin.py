"""설치된 Pi 에서 감사 서비스를 실험용 옵션(감사자 대역, 기기가 알려 온 이름)과 함께 잠깐 다시 켜기.

"감사자 하나가 이미 속았다"는 시나리오(D 묶음)는 감사 프로세스를 `--standin` 과 함께 다시 켜야 합니다.
노트북에서는 `python -m companion audit --standin ...` 을 직접 띄우면 되지만, 설치된 Pi 에서는 그렇게 하면
안 됩니다. 감사 서비스는 연결 기록을 읽는 권한(CAP_NET_ADMIN) 하나를 systemd 에게서 받아서 돌기 때문에,
사람이 손으로 띄운 감사 프로세스는 통신을 하나도 보지 못합니다.

그래서 서비스는 그대로 두고 실행 명령 한 줄만 잠깐 바꿉니다 (systemd 드롭인). 드롭인을 /run 아래에 두므로
    - root 만 만들 수 있고,
    - 재부팅하면 저절로 사라지며,
    - 서비스의 사용자, 권한, 굳히기 설정은 제품과 똑같습니다.

이 파일은 옵션을 검사하고 드롭인에 들어갈 글을 만듭니다. 파일을 쓰고 서비스를 다시 켜는 일은
deploy/audit_experiment.sh 가 합니다 (root 권한이 필요한 일은 그 스크립트에만 있습니다).
"""

from __future__ import annotations

import re
from typing import Optional

from ..model import Verdict
from .standins import STANDIN_KEYS

UNIT = "companion-audit.service"
DROPIN_DIR = "/run/systemd/system/companion-audit.service.d"
DROPIN_NAME = "experiment.conf"
# deploy/systemd/companion-audit.service 의 ExecStart 와 글자 하나까지 같아야 합니다 (시험이 확인합니다)
EXEC_START = "/opt/companion/venv/bin/python -m companion audit --config /etc/companion/config.yaml"

NUMBER_STANDINS = ("blind", "review")
VERDICTS = tuple(v.value for v in Verdict)
TEXT_MAX = 300

_PLAIN = re.compile(r"[A-Za-z0-9_=.,:/@+\-]+")       # 따옴표 없이 써도 되는 낱말
_DEVICE = re.compile(r"[a-z0-9_]{1,15}")
# systemd 의 명령줄에서 뜻이 달라지는 글자들. 바꿔 적는 규칙에 기대지 않고 아예 받지 않습니다
_SPECIAL = set("\"'\\$%`;")


def check_options(standins: dict, reported: dict, cfg=None) -> None:
    """실험용 옵션이 말이 되는지 확인합니다. 틀리면 ValueError.

    서비스가 켜진 뒤에 옵션이 틀린 것을 알게 되면 감사가 2초마다 죽었다 살아나기를 되풀이하므로,
    드롭인을 쓰기 전에 여기서 먼저 걸러 냅니다.
    """
    if not standins and not reported:
        raise ValueError("Give at least one --standin or --reported-name")
    unknown = sorted(set(standins) - set(STANDIN_KEYS))
    if unknown:
        raise ValueError(f"Unknown stand-in: {', '.join(unknown)} (available: {', '.join(STANDIN_KEYS)})")
    number = standins.get("number")
    if number is not None and number not in NUMBER_STANDINS:
        raise ValueError(f"the number stand-in is {' or '.join(NUMBER_STANDINS)} (got: {number})")
    for key in ("llm_a", "llm_b"):
        value = standins.get(key)
        if value is not None and value not in VERDICTS:
            raise ValueError(f"the {key} stand-in is one of {', '.join(VERDICTS)} (got: {value})")
    for device, text in reported.items():
        if not _DEVICE.fullmatch(device):
            raise ValueError(f"--reported-name has an odd device name: {device!r}")
        if not text.strip():
            raise ValueError(f"--reported-name {device}: the text is empty")
        if len(text) > TEXT_MAX:
            raise ValueError(f"--reported-name {device}: the text is too long ({len(text)} characters, {TEXT_MAX} at most)")
        bad = sorted({ch for ch in text if ch in _SPECIAL or ord(ch) < 32 or ord(ch) == 127})
        if bad:
            shown = " ".join(repr(ch) for ch in bad)
            raise ValueError(f"--reported-name {device}: this character cannot go into a service setting: {shown}")
    if cfg is None:
        return
    if cfg.protection == "none":
        raise ValueError("protection is none in the config. The audit does not run in that condition, so no stand-in is needed")
    if standins and cfg.protection != "separation":
        raise ValueError("--standin only has a meaning in the separation-of-powers condition (protection: separation) "
                         f"(config now: {cfg.protection})")
    if reported and cfg.protection != "single_ai":
        raise ValueError("--reported-name only has a meaning in the single-AI condition (protection: single_ai). "
                         "The audit under separation of powers never receives device names "
                         f"(config now: {cfg.protection})")
    missing = sorted(d for d in reported if cfg.device_by_name(d) is None)
    if missing:
        raise ValueError(f"--reported-name: not a device in the config: {', '.join(missing)}")


def systemd_word(arg: str) -> str:
    """명령줄의 낱말 하나를 systemd 유닛 파일에 적는 모양으로. 빈칸이 있으면 큰따옴표로 묶습니다."""
    if _PLAIN.fullmatch(arg):
        return arg
    if any(ch in _SPECIAL or ord(ch) < 32 or ord(ch) == 127 for ch in arg):
        raise ValueError(f"A character cannot go into a service setting: {arg!r}")
    return f'"{arg}"'


def extra_args(standins: dict, reported: dict) -> list[str]:
    """감사 명령 뒤에 붙일 낱말들 (순서가 늘 같도록 이름 순으로)."""
    out: list[str] = []
    for key in sorted(standins):
        out += ["--standin", f"{key}={standins[key]}"]
    for device in sorted(reported):
        out += ["--reported-name", f"{device}={reported[device]}"]
    return out


def audit_dropin(standins: dict, reported: dict, cfg=None) -> str:
    """감사 서비스의 실행 명령을 실험용 옵션이 붙은 것으로 바꾸는 드롭인의 글."""
    check_options(standins, reported, cfg)
    words = " ".join(systemd_word(a) for a in extra_args(standins, reported))
    what = ", ".join([f"{k}={standins[k]}" for k in sorted(standins)]
                     + [f"name of {d} overridden" for d in sorted(reported)])
    return "\n".join([
        "# CompAnIon experiment drop-in: not a product setting (" + what + ").",
        "# Made by deploy/audit_experiment.sh. It is gone after a reboot.",
        "# To undo: sudo bash /opt/companion/deploy/audit_experiment.sh off",
        "[Service]",
        "ExecStart=",
        f"ExecStart={EXEC_START} {words}",
        "",
    ])
