"""앱에서 AI 모델 고르기, 로그인 완료 탭의 얼굴, 행정이 아는 지금 시각 (2026-12-12).

- 행정은 가장 센 모델이 필요 없으므로, 고른 것이 없으면 목록에서 가볍고 빠른 모델로 시작합니다.
- 앱은 행정이 알린 목록에서만 고르고, 고르기도 다른 AI 명령처럼 봉인해 행정에게 넘깁니다.
"""

from __future__ import annotations

import os
import stat
import time

from test_aiconnect import KEY, ExecRig, FakeHome
from test_chatgpt import bundle, cg_gate, chatgpt_rig

from companion import aiconnect
from companion.aiconnect import ConnectError, KeyStore
from companion.aiconnect import openrouter_models as real_openrouter_models   # conftest 가 바꿔 끼우기 전의 진짜
from companion.appgate.server import FACE_SVG, callback_page
from companion.executive.brain import ChatGPTBrain, OpenRouterBrain, brain_info, make_brain
from companion.executive.service import ExecutiveService


def test_openrouter_model_list_keeps_claude_models_that_use_tools():
    rows = {"data": [
        {"id": "anthropic/claude-haiku-5.5", "name": "Anthropic: Claude Haiku 5.5", "supported_parameters": ["tools"]},
        {"id": "anthropic/claude-sonnet-5.5", "name": "Anthropic: Claude Sonnet 5.5", "supported_parameters": ["tools", "x"]},
        {"id": "anthropic/claude-old", "name": "Anthropic: Old", "supported_parameters": ["temperature"]},   # 도구 없음
        {"id": "openai/gpt-6.2-sol", "name": "OpenAI: GPT-6.2 Sol", "supported_parameters": ["tools"]},      # Claude 아님
        {"id": "anthropic/claude-opus-5.5", "name": "Anthropic: Claude Opus 5.5"},                          # 칸 없음 → 받음
    ]}
    calls = []

    def http(method, url, body=None, token="", **kw):
        calls.append((method, url))
        return 200, rows

    got = real_openrouter_models(http)
    assert calls == [("GET", "https://openrouter.ai/api/v1/models")]
    assert got == [{"id": "anthropic/claude-haiku-5.5", "name": "Claude Haiku 5.5"},
                   {"id": "anthropic/claude-sonnet-5.5", "name": "Claude Sonnet 5.5"},
                   {"id": "anthropic/claude-opus-5.5", "name": "Claude Opus 5.5"}]
    assert aiconnect.pick_model(got) == "anthropic/claude-haiku-5.5"          # 가벼운 쪽
    for status, data, why in ((502, None, "unreachable"), (200, {"data": []}, "no_models"), (404, None, "error")):
        try:
            real_openrouter_models(lambda *a, **k: (status, data))
        except ConnectError as e:
            assert e.code == why
        else:
            raise AssertionError(why)


def test_keystore_keeps_the_chosen_openrouter_model(tmp_path):
    ks = KeyStore(path=str(tmp_path / "exec" / "openrouter.key"))
    assert ks.load_model() == ""
    assert ks.save(KEY) and ks.save_model("anthropic/claude-sonnet-5.5")
    path = str(tmp_path / "exec" / "openrouter.key.model")
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600 and ks.load_model() == "anthropic/claude-sonnet-5.5"
    assert not ks.save_model("bad model; rm -rf") and ks.load_model() == "anthropic/claude-sonnet-5.5"
    ks.forget()                                    # 끊으면 고른 모델도 지움
    assert ks.load() == "" and ks.load_model() == "" and not os.path.exists(path)
    mem = KeyStore()                               # 저장할 곳이 없으면 이번 실행 동안만
    assert mem.save_model("anthropic/claude-haiku-5.5") and mem.load_model() == "anthropic/claude-haiku-5.5"


def test_executive_switches_the_chatgpt_model(cfg, tmp_path):
    rig = chatgpt_rig(cfg, tmp_path)
    rig.send(bundle())
    assert rig.results()[-1]["model"] == "gpt-6.1-terra"
    rig.send({"model": "gpt-6.3-astra"})
    assert rig.results()[-1] == {"via": "chatgpt", "model": "gpt-6.3-astra", "tail": "", "state": "model_set", "why": ""}
    assert rig.svc.brain.model == "gpt-6.3-astra" and rig.svc.chatgpt_store.load()["model"] == "gpt-6.3-astra"
    health = [p for t, p in rig.heard if t == "exec.health"][-1]
    assert health["ai"]["model"] == "gpt-6.3-astra" and len(health["models"]) == 3
    # 목록에 없는 것은 받지 않음
    rig.send({"model": "gpt-not-listed"})
    assert rig.results()[-1]["state"] == "failed" and rig.results()[-1]["why"] == "unknown_model"
    assert rig.svc.brain.model == "gpt-6.3-astra"


def test_executive_switches_the_openrouter_model(cfg, tmp_path):
    ks = KeyStore(path=str(tmp_path / "exec" / "openrouter.key"))
    rig = ExecRig(cfg, ks)
    rig.send({"model": "anthropic/claude-sonnet-5.5"})                    # 아직 연결 전
    assert rig.results()[-1]["why"] == "not_connected"
    rig.send({"code": "good-code-1", "verifier": "v" * 64})
    health = [p for t, p in rig.heard if t == "exec.health"][-1]
    assert [m["id"] for m in health["models"]] == ["anthropic/claude-haiku-5.5", "anthropic/claude-sonnet-5.5"]
    rig.send({"model": "anthropic/claude-sonnet-5.5"})
    assert rig.results()[-1]["state"] == "model_set" and rig.results()[-1]["model"] == "anthropic/claude-sonnet-5.5"
    assert rig.svc.brain.model == "anthropic/claude-sonnet-5.5" and ks.load_model() == "anthropic/claude-sonnet-5.5"
    # 다시 켜면 고른 모델로 (from_config 와 같은 길)
    brain, _ = make_brain(cfg, ks.load(), model=ks.load_model())
    assert isinstance(brain, OpenRouterBrain) and brain_info(brain, cfg)["model"] == "anthropic/claude-sonnet-5.5"
    # 다시 연결하면 기본 모델부터
    rig.send({"code": "good-code-2", "verifier": "w" * 64})
    assert rig.svc.brain.model == cfg.executive.openrouter_model and ks.load_model() == ""


def test_gateway_passes_only_listed_models(cfg, clock):
    g = cg_gate(cfg, clock)
    try:
        g.core.as_role("exec").publish("exec.health", {
            "code": "ok", "ai": {"via": "chatgpt", "model": "gpt-6.1-terra"}, "keybox": g.box.pub,
            "models": [{"id": "gpt-6.1-terra", "name": "GPT-6.1 Terra"}, {"id": "gpt-6.2-sol", "name": "GPT-6.2 Sol"},
                       {"id": "bad id", "name": "x"}]})
        deadline = time.monotonic() + 3
        while not g.gate.feed.ai_part().get("models") and time.monotonic() < deadline:
            time.sleep(0.02)
        assert [m["id"] for m in g.gate.feed.ai_part()["models"]] == ["gpt-6.1-terra", "gpt-6.2-sol"]
        assert g.post("/api/ai/model", {"model": "gpt-6.2-sol"})[0] == 401             # 연결 코드 전
        g.pair()
        status, _, data = g.post("/api/ai/model", {"model": "gpt-6.2-sol"})
        assert status == 200 and data == {"ok": True} and g.boxes[-1] == {"model": "gpt-6.2-sol"}
        assert g.post("/api/ai/model", {"model": "gpt-6.3-astra"})[2]["code"] == "unknown_model"
        assert g.post("/api/ai/model", {"model": "a b"})[2]["code"] == "bad_request"
        assert g.post("/api/ai/model", {"model": "gpt-6.2-sol"}, headers={"Origin": "http://evil.example"})[0] == 403
        assert len(g.boxes) == 1
        # 행정이 바꿨다고 알리면 기록에 남음
        g.core.as_role("exec").publish("exec.ai", {"via": "chatgpt", "model": "gpt-6.2-sol", "tail": "",
                                                   "state": "model_set", "why": ""})
        deadline = time.monotonic() + 3
        while g.gate.feed.ai_part().get("state") != "model_set" and time.monotonic() < deadline:
            time.sleep(0.02)
        assert g.gate.feed.ai_part()["model"] == "gpt-6.2-sol"
        logs = [r for r in g.gate.store.log if r["code"] == "ai_model_set"]
        assert logs and logs[-1]["model"] == "gpt-6.2-sol"
    finally:
        g.close()


def test_sign_in_tab_shows_the_character():
    assert FACE_SVG.startswith('<svg class="face"') and 'class="f-e1"' in FACE_SVG and 'class="f-e2"' in FACE_SVG
    page = callback_page("sent", "ko", "chatgpt")
    assert FACE_SVG in page and 'data-mood="calm"' in page and "<script" not in page
    assert "<figcaption>이온</figcaption>" in page                     # 캐릭터 이름 (팀 결정)
    assert '<li class="done"><i aria-hidden="true"></i>ChatGPT 로그인</li>' in page
    assert '<li class="now"><i aria-hidden="true"></i>행정이 확인하는 중</li>' in page
    bad = callback_page("expired", "en", "openrouter")
    assert 'data-mood="alert"' in bad and "callback-steps" not in bad and FACE_SVG in bad
    assert "<figcaption>Ion</figcaption>" in bad


def test_chatgpt_model_from_the_config_wins(cfg, tmp_path):
    cfg.executive.chatgpt_model = "gpt-6.2-sol"                     # 설정에 적은 모델이 목록에 있으면 그것
    rig = chatgpt_rig(cfg, tmp_path)
    rig.send(bundle())
    assert isinstance(rig.svc.brain, ChatGPTBrain) and rig.svc.brain.model == "gpt-6.2-sol"


def test_a_sign_in_saved_without_a_list_gets_one_and_the_light_model(cfg, tmp_path):
    """이전 판에서 연결한 ChatGPT (목록 없이 첫 모델이 저절로 골라짐): 켜지면 목록을 받고 가벼운 모델로 바꿉니다."""
    from companion.aiconnect import ChatGPTSession
    from companion.bus import LocalBus
    rig = chatgpt_rig(cfg, tmp_path)
    rig.send(bundle())
    store = rig.svc.chatgpt_store
    old = store.load()
    old.pop("models")
    old["model"] = "gpt-6.3-astra"                     # 이전 판은 목록의 첫 모델을 썼음
    assert store.save(old) and store.load()["models"] == []
    brain, code = make_brain(cfg, "", ChatGPTSession(store.load(), store, rig.iss.http))
    bus = LocalBus(cfg.device_names)
    heard = []
    bus.as_role("tool").subscribe("exec.health", lambda t, p: heard.append(p))
    svc = ExecutiveService(cfg, bus.as_role("exec"), FakeHome(cfg.home_assistant.allow_entities), brain,
                           brain_health=code, chatgpt_store=store)
    svc._cg_http = rig.iss.http
    assert svc._models == [] and svc._models_due
    svc.tick()
    assert not svc._models_due and svc.brain.model == "gpt-6.1-terra"
    saved = store.load()
    assert saved["model"] == "gpt-6.1-terra" and [m["id"] for m in saved["models"]] == [
        "gpt-6.3-astra", "gpt-6.2-sol", "gpt-6.1-terra"]
    assert heard and [m["id"] for m in heard[-1]["models"]] == ["gpt-6.3-astra", "gpt-6.2-sol", "gpt-6.1-terra"]
    # 목록이 있으면 다시 받지 않고, 사람이 고른 모델은 그대로
    svc._set_model("gpt-6.2-sol")
    calls = len(rig.iss.calls)
    svc2 = ExecutiveService(cfg, LocalBus(cfg.device_names).as_role("exec"), FakeHome(cfg.home_assistant.allow_entities),
                            make_brain(cfg, "", ChatGPTSession(store.load(), store, rig.iss.http))[0],
                            brain_health="ok", chatgpt_store=store)
    svc2._cg_http = rig.iss.http
    svc2.tick()
    assert svc2.brain.model == "gpt-6.2-sol" and not [c for c in rig.iss.calls[calls:] if c[1].endswith("/models")]


def test_the_stand_in_says_its_name(cfg):
    """캐릭터 이름은 이온 (팀 결정). AI 가 연결되지 않아도 이름을 물으면 답합니다."""
    from companion.executive.brain import ScriptedBrain, line
    rig = ExecRig(cfg)
    brain = ScriptedBrain(cfg)
    assert brain.respond("What's your name?", rig.svc.toolbox) == line("name", "en")
    assert line("name", "en").startswith("I'm Ion") and line("name", "ko").startswith("저는 이온이에요")
    brain.lang = "ko"
    assert brain.respond("넌 이름이 뭐야?", rig.svc.toolbox) == line("name", "ko")
    assert brain.respond("너는 누구야", rig.svc.toolbox) == line("name", "ko")
