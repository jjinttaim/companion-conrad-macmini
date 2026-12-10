"""설정 파일 읽기: 오타와 설계를 깨는 설정을 일찍 잡는지."""

from __future__ import annotations

import copy
from pathlib import Path

import pytest
import yaml
from conftest import raw_config

from companion.config import ConfigError, load_config, parse_config
from companion.model import DeviceKind


def test_good_config_parses(cfg):
    assert cfg.device_names == {"living", "fakeplug", "door", "desk_plug", "desk_lamp"}
    living = cfg.device_by_name("living")
    assert living.kind == DeviceKind.CAMERA and living.can_cut and living.relay_channel == 0
    assert living.display == "Living room camera"
    assert not cfg.device_by_name("desk_plug").can_cut          # 220V 기기는 끊지 않는다
    assert cfg.protection == "separation"
    assert cfg.executive.model == "claude-haiku-5-5"
    assert cfg.screen.resolution == "auto" and cfg.screen.view == "auto"


def test_empty_config_uses_defaults():
    cfg = parse_config(None)
    assert cfg.devices == [] and cfg.judge.mode == "serial" and cfg.network.wifi_channel == 6


def bad(mutate) -> str:
    raw = copy.deepcopy(raw_config())
    mutate(raw)
    with pytest.raises(ConfigError) as e:
        parse_config(raw)
    return str(e.value)


def test_unknown_keys_are_rejected():
    assert "unknown key" in bad(lambda r: r.update(judgee={}))
    assert "judge" in bad(lambda r: r["judge"].update(prot="x"))
    assert "living" in bad(lambda r: r["devices"][0].update(relay=1))
    assert "audit.llm" in bad(lambda r: r["audit"]["llm"].update(modle="x"))


def test_device_rules():
    assert "lowercase" in bad(lambda r: r["devices"][0].update(name="Living Room"))
    assert "kind" in bad(lambda r: r["devices"][0].update(kind="tv"))
    assert "MAC" in bad(lambda r: r["devices"][0].update(mac="02:00:00"))
    assert "relay_channel" in bad(lambda r: r["devices"][0].update(relay_channel=9))
    assert "relay_channel" in bad(lambda r: r["devices"][0].update(relay_channel=True))
    # 이름, MAC, 릴레이 번호는 겹치면 안 된다
    assert "name" in bad(lambda r: r["devices"][1].update(name="living"))
    assert "mac" in bad(lambda r: r["devices"][1].update(mac="02:00:00:00:00:01"))
    assert "relay_channel" in bad(lambda r: r["devices"][1].update(relay_channel=0))


def test_mains_devices_cannot_have_a_relay():
    """220V 기기에 릴레이 번호를 주면 멈춘다 (판사 칩은 저전압 DC 만 끊는다)."""
    msg = bad(lambda r: r["devices"][3].update(relay_channel=3))
    assert "220V" in msg


def test_mac_is_normalised():
    raw = raw_config()
    raw["devices"][0]["mac"] = "02-00-00-00-00-0A"
    assert parse_config(raw).device_by_name("living").mac == "02:00:00:00:00:0a"


def test_executive_can_only_be_given_lights_and_plugs():
    """카메라를 행정 AI 의 조작 목록에 넣으면 설정 단계에서 막는다."""
    assert "camera.living" in bad(lambda r: r["home_assistant"]["allow_entities"].append("camera.living"))
    assert "lock.front" in bad(lambda r: r["home_assistant"]["allow_entities"].append("lock.front"))

    def camera_as_switch(r):                       # 카메라에 switch 이름을 붙여 넣는 경우
        r["devices"][0]["ha_entity"] = "switch.living_cam"
        r["home_assistant"]["allow_entities"].append("switch.living_cam")
    assert "switch.living_cam" in bad(camera_as_switch)


def test_routines_must_use_known_devices_and_actions():
    assert "routines" in bad(lambda r: r["executive"]["routines"].update(x=[{"device": "nope", "action": "turn_on"}]))
    assert "routines" in bad(lambda r: r["executive"]["routines"].update(x=[{"device": "desk_lamp", "action": "open"}]))
    assert "routines" in bad(lambda r: r["executive"]["routines"].update(x="desk_lamp"))


def test_value_ranges():
    assert "protection" in bad(lambda r: r.update(protection="strong"))
    assert "wifi_channel" in bad(lambda r: r.update(network={"wifi_channel": 36}))
    assert "home_net" in bad(lambda r: r.update(network={"home_net": "our wifi"}))
    assert "flip" in bad(lambda r: r.update(screen={"flip": "both"}))
    assert "judge.mode" in bad(lambda r: r["judge"].update(mode="usb"))


def test_secrets_come_from_environment(cfg, monkeypatch):
    monkeypatch.setenv("HA_TOKEN", "tok-1")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "key-1")
    monkeypatch.delenv("AUDIT_B_API_KEY", raising=False)
    assert cfg.home_assistant.token == "tok-1"
    assert cfg.executive.api_key == "key-1"
    assert cfg.audit.llm.cloud_api_key == ""


def test_paths_resolve_next_to_the_config_file(tmp_path):
    p = tmp_path / "config.yaml"
    p.write_text(yaml.safe_dump(raw_config()), encoding="utf-8")
    cfg = load_config(str(p))
    assert cfg.resolve("data/x.json") == str(tmp_path / "data" / "x.json")
    assert cfg.resolve("/abs/x") == "/abs/x"


def test_example_config_is_valid():
    """배포하는 예시 설정 파일이 지금 코드와 맞는지."""
    example = Path(__file__).resolve().parents[1] / "config.example.yaml"
    cfg = load_config(str(example))
    assert cfg.devices and cfg.protection == "separation"
    cams = [d for d in cfg.devices if d.kind == DeviceKind.CAMERA]
    assert cams and all(d.ha_entity not in cfg.home_assistant.allow_entities for d in cams)


def test_window_log_sits_next_to_the_baseline(tmp_path):
    """정상 수집 파일은 감사의 기준 파일 옆에 둔다 (허브의 data_dir 과 폴더를 나눌 수 있게)."""
    from conftest import raw_config

    cfg = parse_config(raw_config(), base_dir=str(tmp_path))
    assert cfg.window_log_path == str(tmp_path / "data" / "windows.csv")
    cfg = parse_config(raw_config(data_dir="/var/lib/companion/hub",
                                  network={"baseline_path": "/var/lib/companion/audit/baseline.json"}),
                       base_dir=str(tmp_path))
    assert cfg.window_log_path == "/var/lib/companion/audit/windows.csv"
    assert cfg.resolve(cfg.data_dir) == "/var/lib/companion/hub"
