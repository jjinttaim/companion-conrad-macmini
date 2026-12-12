"""시험 공통 준비물."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from companion.judiciary.judge_link import SimJudgeLink, build_sim  # noqa: E402

BSSID = "02:00:00:00:00:aa"       # 시뮬레이터의 우리 공유기 주소
ROGUE = "02:00:00:00:00:ee"       # 남의 공유기


@pytest.fixture(scope="session")
def sim_binary():
    """판사 칩 시뮬레이터. C 컴파일러가 없으면 이 시험들은 건너뜁니다."""
    path = build_sim()
    if path is None:
        pytest.skip("judge_sim not found (build it with make -C firmware/host)")
    return path


@pytest.fixture
def sim(sim_binary):
    """기본 설정(차단 켜짐, 공유기 감시 켜짐)의 판사 칩 시뮬레이터."""
    links = []

    def make(**options) -> SimJudgeLink:
        options.setdefault("grace", 5)
        link = SimJudgeLink(sim_binary, **options)
        links.append(link)
        return link

    yield make
    for link in links:
        link.close()


def raw_config(**over) -> dict:
    """시뮬레이터의 예시 기기 4개와 같은 설정 (dict). over 로 맨 위 항목을 바꿉니다."""
    raw = {
        "devices": [
            {"name": "living", "kind": "camera", "mac": "02:00:00:00:00:01", "label": "Living room camera",
             "relay_channel": 0, "thresh_bps": 50000, "sustain_sec": 3, "silent_sec": 20},
            {"name": "fakeplug", "kind": "fake_plug", "mac": "02:00:00:00:00:02", "label": "Test plug",
             "relay_channel": 1, "thresh_bps": 5000, "sustain_sec": 3, "silent_sec": 20},
            {"name": "door", "kind": "camera", "mac": "02:00:00:00:00:03", "label": "Front door camera",
             "relay_channel": 2, "thresh_bps": 50000, "sustain_sec": 3, "silent_sec": 20},
            {"name": "desk_plug", "kind": "plug", "mac": "02:00:00:00:00:04", "label": "Desk plug",
             "ha_entity": "switch.desk_plug", "thresh_bps": 20000, "sustain_sec": 3, "silent_sec": 0},
            {"name": "desk_lamp", "kind": "light", "label": "Desk lamp", "ha_entity": "light.desk_lamp"},
        ],
        "judge": {"mode": "sim"},
        "home_assistant": {"enabled": False, "allow_entities": ["switch.desk_plug", "light.desk_lamp"]},
        "executive": {"provider": "scripted",
                      "routines": {"good_night": [{"device": "desk_lamp", "action": "turn_off"},
                                                  {"device": "desk_plug", "action": "turn_off"}]}},
        "audit": {"llm": {"enabled": False}},
        "speech": {"model_dir": "voice"},        # 시험마다 빈 폴더 (개발 기계에 받아 둔 모델을 읽지 않게)
    }
    raw.update(over)
    return raw


@pytest.fixture
def cfg(tmp_path):
    from companion.config import parse_config
    return parse_config(raw_config(), base_dir=str(tmp_path))


class Clock:
    """손으로 돌리는 시계."""

    def __init__(self, t: float = 1_000_000.0):
        self.t = t

    def __call__(self) -> float:
        return self.t

    def tick(self, sec: float) -> None:
        self.t += sec


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture(autouse=True)
def _no_openrouter_model_list(monkeypatch):
    """행정이 OpenRouter 모델 목록을 받으러 인터넷에 나가지 않게 (시험은 바깥에 닿지 않음). 목록을 보는 시험은 따로 바꿔 끼움."""
    from companion import aiconnect
    monkeypatch.setattr(aiconnect, "openrouter_models", lambda http=None, key="": [
        {"id": "anthropic/claude-haiku-5.5", "name": "Claude Haiku 5.5"},
        {"id": "anthropic/claude-sonnet-5.5", "name": "Claude Sonnet 5.5"}])
