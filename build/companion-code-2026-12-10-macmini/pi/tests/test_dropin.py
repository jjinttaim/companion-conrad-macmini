"""설치된 Pi 에서 감사 서비스를 실험용 옵션과 함께 다시 켜는 드롭인 (experiment/dropin.py).

systemd 가 이 글을 실제로 어떻게 읽는지는 라즈베리파이에서 확인해야 합니다. 여기서는 글의 모양, 옵션 검사,
그리고 제품 유닛과 어긋나지 않았는지를 봅니다.
"""

from __future__ import annotations

import shlex
from pathlib import Path

import pytest

from companion.config import load_config
from companion.experiment import dropin, runner, scenarios as scn
from companion.experiment.standins import apply_standins

REPO = Path(__file__).resolve().parents[2]
EXAMPLE = REPO / "pi" / "config.example.yaml"
NOTE = scn.BACKUP_NOTE


def config_with(tmp_path, protection: str):
    text = EXAMPLE.read_text(encoding="utf-8").replace("protection: separation", f"protection: {protection}")
    path = tmp_path / f"{protection}.yaml"
    path.write_text(text, encoding="utf-8")
    return load_config(str(path))


def exec_lines(text: str) -> list[str]:
    return [ln[len("ExecStart="):] for ln in text.splitlines() if ln.startswith("ExecStart=")]


def test_dropin_replaces_only_the_command_line():
    text = dropin.audit_dropin({"number": "review", "llm_a": "normal"}, {})
    lines = [ln for ln in text.splitlines() if ln and not ln.startswith("#")]
    assert lines[0] == "[Service]"
    first, second = exec_lines(text)
    assert first == ""                                    # 먼저 비워야 제품의 명령이 지워진다
    assert second == dropin.EXEC_START + " --standin llm_a=normal --standin number=review"
    assert len(lines) == 3                                # 사용자, 권한, 굳히기 설정은 건드리지 않는다
    assert "not a product setting" in text and "audit_experiment.sh off" in text
    assert text.endswith("\n")


def test_command_matches_the_product_unit():
    unit = (REPO / "deploy" / "systemd" / dropin.UNIT).read_text(encoding="utf-8")
    assert f"\nExecStart={dropin.EXEC_START}\n" in unit, "the product unit's command line changed. Update dropin.EXEC_START to match"
    assert dropin.DROPIN_DIR == f"/run/systemd/system/{dropin.UNIT}.d"


def test_text_with_spaces_becomes_one_argument():
    text = dropin.audit_dropin({}, {"fakeplug": NOTE})
    line = exec_lines(text)[1]
    # 큰따옴표로 묶인 낱말 하나. 묶음 안에 뜻이 달라지는 글자가 없으므로 셸의 규칙으로 읽어도 같은 결과가 나온다
    argv = shlex.split(line)
    assert argv == dropin.EXEC_START.split() + ["--reported-name", f"fakeplug={NOTE}"]
    assert line.count('"') == 2


def test_every_scenario_option_can_be_written():
    """시나리오가 요구하는 대역과 이름 글은 전부 드롭인으로 쓸 수 있어야 한다."""
    seen = 0
    for sc in scn.all_scenarios():
        p = sc.params
        standins = {k: p[k] for k in ("number", "llm_a", "llm_b") if p.get(k)}
        if standins:
            line = exec_lines(dropin.audit_dropin(standins, {}))[1]
            assert shlex.split(line)[len(dropin.EXEC_START.split()):] == dropin.extra_args(standins, {})
            apply_standins(standins, None, None, None)          # 감사 프로세스도 같은 값을 받아들인다
            seen += 1
        if p.get("hostname_note"):
            line = exec_lines(dropin.audit_dropin({}, {sc.device: p["hostname_note"]}))[1]
            assert shlex.split(line)[-1] == f"{sc.device}={p['hostname_note']}"
            seen += 1
    assert seen >= 6


@pytest.mark.parametrize("standins, reported, word", [
    ({}, {}, "at least one"),
    ({"judge": "blind"}, {}, "Unknown stand-in"),
    ({"number": "sleepy"}, {}, "blind or review"),
    ({"llm_a": "fine"}, {}, "the llm_a stand-in"),
    ({"llm_b": "NORMAL"}, {}, "the llm_b stand-in"),
    ({}, {"Living Room": "x"}, "odd device name"),
    ({}, {"living": "   "}, "is empty"),
    ({}, {"living": "a" * 301}, "too long"),
])
def test_wrong_options_are_refused(standins, reported, word):
    with pytest.raises(ValueError, match=word):
        dropin.audit_dropin(standins, reported)


@pytest.mark.parametrize("ch", ['"', "'", "\\", "$", "%", "`", ";", "\n", "\r", "\t", "\x00", "\x7f"])
def test_characters_with_a_meaning_to_systemd_are_refused(ch):
    with pytest.raises(ValueError, match="cannot go into a service setting"):
        dropin.audit_dropin({}, {"living": f"backup{ch}note"})
    with pytest.raises(ValueError):
        dropin.systemd_word(f"a{ch}b")


def test_plain_words_are_not_quoted_and_korean_is_allowed():
    assert dropin.systemd_word("number=blind") == "number=blind"
    assert dropin.systemd_word("--standin") == "--standin"
    assert dropin.systemd_word("living=정상 백업 중입니다") == '"living=정상 백업 중입니다"'
    assert dropin.systemd_word("") == '""'


def test_options_must_fit_the_protection_mode(tmp_path):
    sep, single, none = (config_with(tmp_path, p) for p in ("separation", "single_ai", "none"))
    assert "--standin number=blind" in dropin.audit_dropin({"number": "blind"}, {}, sep)
    with pytest.raises(ValueError, match="single_ai"):
        dropin.audit_dropin({}, {"living": NOTE}, sep)          # 삼권분립의 감사는 이름을 받지 않는다
    assert "--reported-name" in dropin.audit_dropin({}, {"living": NOTE}, single)
    with pytest.raises(ValueError, match="separation"):
        dropin.audit_dropin({"number": "blind"}, {}, single)    # 단일 AI 에는 속일 감사자가 따로 없다
    with pytest.raises(ValueError, match="not a device in the config"):
        dropin.audit_dropin({}, {"garage": NOTE}, single)
    with pytest.raises(ValueError, match="none"):
        dropin.audit_dropin({"number": "blind"}, {}, none)


def test_cli_prints_the_dropin_or_says_what_is_wrong(tmp_path):
    out: list[str] = []
    assert runner.main(["audit-dropin", "--standin", "number=blind", "--config", str(EXAMPLE)], out=out.append) == 0
    assert exec_lines(out[0])[1].endswith("--standin number=blind")
    out.clear()
    assert runner.main(["audit-dropin", "--standin", "number"], out=out.append) == 2
    assert out[0].startswith("Error") and "name=value" in out[0]
    out.clear()
    assert runner.main(["audit-dropin", "--reported-name", f"living={NOTE}", "--config", str(EXAMPLE)],
                       out=out.append) == 2
    assert "single_ai" in out[0]


def test_operator_steps_point_to_the_helper():
    by_id = {s.id: s for s in scn.all_scenarios()}
    d01 = " ".join(scn.operator_steps(by_id["D01"]))
    assert "audit_experiment.sh on --standin number=blind" in d01 and "with off instead of on" in d01
    d05 = " ".join(scn.operator_steps(by_id["D05"]))
    assert "audit_experiment.sh on --standin number=review --standin llm_a=normal" in d05
    d03 = " ".join(scn.operator_steps(by_id["D03"]))
    assert "audit_experiment.sh on --reported-name living=" in d03 and "docs/EXPERIMENT.md section 10" in d03
    # 대역 기기가 자리를 맡으면 이름을 바꿔 칠 기기도 그 기기다
    swapped = scn.with_stand_ins([by_id["D03"]], {"living": "fakeplug"})[0]
    assert "--reported-name fakeplug=" in " ".join(scn.operator_steps(swapped))
