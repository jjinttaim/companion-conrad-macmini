"""판사 칩 버튼으로 등록한 기기를 맥미니 쪽 설정에 붙입니다 (판사 칩 v0.4).

기기의 진짜 목록은 판사 칩 안에 있습니다. 판사 칩은 켜질 때와 STATUS 를 받을 때 DEV 줄로 목록을 알려 주고,
허브가 그것을 모아 judge.devices 로 내보냅니다. 행정, 감사, 화면, 앱은 각자 이 파일의 JudgeDevices 로 자기
설정(cfg.devices)에 등록 기기를 붙이거나 뺍니다. config.yaml 파일은 고치지 않습니다. 맥미니를 다시 켜면 판사
칩에게서 목록을 다시 받습니다.

규칙
- 판사 칩이 펌웨어에 적힌 기기(factory)라고 한 것은 건드리지 않습니다. 그 기기는 config.yaml 에도 적혀 있어야
  합니다 (어긋나면 허브가 judge_device_mismatch 로 알립니다).
- 버튼으로 등록한 기기(enrolled, learning)는, config.yaml 에 같은 이름의 기기가 있으면 그쪽을 씁니다. 사람이
  이름표(label), 종류, Home Assistant 엔티티를 붙여 주고 싶을 때 config.yaml 에 같은 이름으로 적으면 됩니다.
- 이름은 다른데 MAC 이 같은 기기가 config.yaml 에 있으면 붙이지 않습니다 (한 기기가 두 이름을 갖지 않게).
- 판사 칩 목록에서 사라진 등록 기기는 맥미니에서도 뺍니다.

맥미니는 판사 칩에게 "이 기기를 등록해라"라고 말할 수 없습니다 (명령은 여전히 CUT, REQ, STATUS 뿐). 이 파일은
판사 칩이 이미 정한 것을 따라 적기만 합니다.
"""

from __future__ import annotations

import re
import threading
from typing import Optional

from .config import Config
from .model import Device, DeviceKind

_NAME = re.compile(r"[a-z0-9_]{1,15}")
_MAC = re.compile(r"([0-9a-f]{2}:){5}[0-9a-f]{2}")
_KIND = re.compile(r"[a-z0-9_]{1,16}")
ORIGINS = ("factory", "enrolled", "learning")
SUSTAIN_SEC = 3                     # 판사 칩 JUDGE_ENROLL_SUSTAIN_SEC 와 같은 값
MAX_ITEMS = 8


def clean_item(raw) -> Optional[dict]:
    """judge.devices 의 기기 하나를 정해진 모양으로. 모양이 다르면 None."""
    if not isinstance(raw, dict):
        return None
    name, mac, kind, origin = raw.get("name"), raw.get("mac"), raw.get("kind", ""), raw.get("origin")
    relay, thresh = raw.get("relay", -1), raw.get("thresh", 0)
    if not isinstance(name, str) or not _NAME.fullmatch(name) or not isinstance(mac, str) or \
            not _MAC.fullmatch(mac) or origin not in ORIGINS or not isinstance(kind, str) or \
            not (kind == "" or _KIND.fullmatch(kind)):
        return None
    if isinstance(relay, bool) or not isinstance(relay, int) or not -1 <= relay <= 7:
        return None
    if isinstance(thresh, bool) or not isinstance(thresh, int) or not 0 <= thresh <= 2 ** 32 - 1:
        return None
    return {"name": name, "kind": kind, "mac": mac, "relay": relay, "thresh": thresh, "origin": origin}


def clean_items(raw) -> Optional[list[dict]]:
    """목록 전체. 하나라도 모양이 다르거나 이름이 겹치면 None (반만 믿지 않는다)."""
    if not isinstance(raw, list) or len(raw) > MAX_ITEMS:
        return None
    out = [clean_item(x) for x in raw]
    if any(x is None for x in out) or len({x["name"] for x in out}) != len(out):
        return None
    return out


def device_from_item(item: dict) -> Device:
    """버튼으로 등록한 기기를 Device 로. 칸이 있으면 저전압 기기(끊을 수 있음), 없으면 감시만."""
    relay = item["relay"] if item["relay"] >= 0 else None
    return Device(name=item["name"], kind=DeviceKind.SENSOR if relay is not None else DeviceKind.UNKNOWN,
                  mac=item["mac"], relay_channel=relay, thresh_bps=int(item["thresh"]) or 50_000,
                  sustain_sec=SUSTAIN_SEC, silent_sec=0, enrolled=True)


def apply_judge_devices(cfg: Config, items: list[dict]) -> tuple[list[str], list[str], list[str]]:
    """cfg.devices 에 판사 칩의 등록 기기를 맞춥니다. (붙인 이름, 뺀 이름, 바뀐 이름) 을 돌려줍니다.

    cfg.devices 는 제자리에서 고치지 않고 새 목록으로 바꿔 끼웁니다. 다른 스레드가 옛 목록을 돌고 있어도
    안전하게 하려는 것입니다.
    """
    mine = {d.name: d for d in cfg.devices if not d.enrolled}
    my_macs = {d.mac: d.name for d in mine.values() if d.mac}
    want: dict[str, Device] = {}
    for item in items:
        if item["origin"] == "factory" or item["name"] in mine:
            continue                    # 펌웨어에 적힌 기기, 또는 config.yaml 이 이름표를 붙여 준 기기
        if my_macs.get(item["mac"], item["name"]) != item["name"]:
            continue                    # 같은 기기가 config.yaml 에 다른 이름으로 있다
        want[item["name"]] = device_from_item(item)
    old = {d.name: d for d in cfg.devices if d.enrolled}
    added = [n for n in want if n not in old]
    removed = [n for n in old if n not in want]
    changed = [n for n in want if n in old and want[n] != old[n]]
    if added or removed or changed:
        cfg.devices = [d for d in cfg.devices if not d.enrolled] + list(want.values())
    return added, removed, changed


class JudgeDevices:
    """서비스 하나가 judge.devices 를 받아 자기 설정에 붙이는 손잡이.

    apply() 는 목록이 지난번과 다를 때만 True 를 돌려줍니다. True 이면 서비스는 기기 목록에서 만든 자기 표
    (행정의 도구 목록, 감사의 기기 표, 앱의 기기 줄)를 다시 만들면 됩니다. 한 프로세스에 여러 서비스가 같은
    cfg 를 나눠 쓰는 경우(데모, 시험)에도, 각자 자기 표를 다시 만들 수 있게 cfg 의 변화가 아니라 받은 목록의
    변화를 봅니다.
    """

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self._sig: Optional[tuple] = None
        self._lock = threading.Lock()

    def apply(self, payload: dict) -> bool:
        items = clean_items((payload or {}).get("devices"))
        if items is None:
            return False
        sig = tuple(sorted(tuple(sorted(i.items())) for i in items))
        with self._lock:
            if sig == self._sig:
                return False
            self._sig = sig
            apply_judge_devices(self.cfg, items)
        return True
