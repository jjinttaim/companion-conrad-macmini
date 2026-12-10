"""집 기기 조작: 허용 목록 밖은 요청조차 보내지 않는지."""

from __future__ import annotations

import pytest
from fakes import FakeHA

from companion.executive.home import FakeHome, HARestHome, HomeError, make_home

ALLOW = ["light.desk_lamp", "switch.desk_plug"]


def err(fn, *a, **kw) -> str:
    with pytest.raises(HomeError) as e:
        fn(*a, **kw)
    return e.value.code


def test_fake_home_switches_allowed_things():
    h = FakeHome(ALLOW)
    h.turn_on("light.desk_lamp", brightness_pct=40)
    h.turn_off("switch.desk_plug")
    s = h.states()
    assert s["light.desk_lamp"]["state"] == "on" and s["light.desk_lamp"]["brightness"] == 40
    assert s["switch.desk_plug"]["state"] == "off"
    assert h.calls[0] == ("light", "turn_on", {"entity_id": "light.desk_lamp", "brightness_pct": 40})


@pytest.mark.parametrize("entity", ["camera.living", "lock.front_door", "light.other", "", None, 3,
                                    "light.desk_lamp\n", "switch.*"])
def test_anything_outside_the_allow_list_is_refused(entity):
    h = FakeHome(ALLOW, extra_entities=["camera.living", "lock.front_door", "light.other"])
    assert err(h.turn_on, entity) == "not_allowed"
    assert err(h.turn_off, entity) == "not_allowed"
    assert not h.calls
    assert set(h.states()) == set(ALLOW)                 # 보이는 것도 허용 목록뿐


def test_allow_list_itself_cannot_hold_other_domains():
    for bad in ("camera.living", "lock.front_door", "script.open_all", "cover.garage"):
        with pytest.raises(HomeError):
            FakeHome(["light.desk_lamp", bad])


def test_brightness_rules():
    h = FakeHome(ALLOW)
    assert err(h.turn_on, "switch.desk_plug", brightness_pct=50) == "bad_value"
    for bad in (0, 101, -5, 2.5, "50", True):
        assert err(h.turn_on, "light.desk_lamp", brightness_pct=bad) == "bad_value"


@pytest.fixture
def ha():
    server = FakeHA()
    yield server
    server.close()


def test_rest_client_talks_to_home_assistant(ha):
    h = HARestHome(ha.url, FakeHA.TOKEN, ALLOW)
    assert h.ping()
    s = h.states()
    assert set(s) == set(ALLOW)                                         # 카메라와 잠금장치는 걸러진다
    assert s["light.desk_lamp"] == {"state": "off", "name": "Desk lamp", "brightness": None}
    h.turn_on("light.desk_lamp", brightness_pct=50)
    last = ha.requests[-1]
    assert (last["method"], last["path"]) == ("POST", "/api/services/light/turn_on")
    assert last["body"] == {"entity_id": "light.desk_lamp", "brightness_pct": 50}
    assert last["headers"]["Authorization"] == f"Bearer {FakeHA.TOKEN}"
    assert h.states()["light.desk_lamp"]["brightness"] == 50
    h.turn_off("switch.desk_plug")
    assert ha.requests[-1]["path"] == "/api/services/switch/turn_off"
    assert ha.entities["switch.desk_plug"]["state"] == "off"


def test_rest_client_refuses_before_sending(ha):
    h = HARestHome(ha.url, FakeHA.TOKEN, ALLOW)
    assert err(h.turn_on, "camera.living") == "not_allowed"
    assert err(h.turn_off, "lock.front_door") == "not_allowed"
    assert ha.requests == []                                            # Home Assistant 에 닿지도 않았다
    assert ha.entities["lock.front_door"]["state"] == "locked"


def test_rest_client_error_codes(ha):
    assert err(HARestHome(ha.url, "wrong-token", ALLOW).states) == "unauthorized"
    assert err(HARestHome("http://127.0.0.1:9", FakeHA.TOKEN, ALLOW, timeout_sec=0.5).states) == "unreachable"
    with pytest.raises(HomeError):
        HARestHome("file:///etc/passwd", "t", ALLOW)


def test_make_home_picks_fake_without_token(cfg, monkeypatch):
    monkeypatch.delenv("HA_TOKEN", raising=False)
    cfg.home_assistant.enabled = True
    assert isinstance(make_home(cfg), FakeHome)
    monkeypatch.setenv("HA_TOKEN", "x")
    assert isinstance(make_home(cfg), HARestHome)
    cfg.home_assistant.enabled = False
    h = make_home(cfg)
    assert isinstance(h, FakeHome) and h.states()["light.desk_lamp"]["name"] == "Desk lamp"
