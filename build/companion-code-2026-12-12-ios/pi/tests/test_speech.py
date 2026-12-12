"""대답 목소리 (appgate/speech.py): 모델 받기와 확인, 글 다듬기, 엔진의 순서, 창구의 /api/speech.

실제 Supertonic 3 모델(약 400 MB)은 여기서 받지 않습니다. 엔진은 입력과 출력 이름이 같은 작은 ONNX 모델로 순서만 보고,
실제 모델로 한국어를 읽혀 받아쓰기로 맞춰 보는 일은 CI(.github/workflows/ios-app.yml 의 voice 작업)가 합니다.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import wave

import pytest

from companion.appgate import speech
from companion.appgate.speech import Speech

from test_phone_gateway import pgate  # noqa: F401  (같은 HTTPS 폰 창구를 씀)


# ---------------------------------------------------------------------------
# 받기와 확인
def test_git_blob_digest_is_what_git_computes(tmp_path):
    p = tmp_path / "hello"
    p.write_bytes(b"hello\n")
    assert speech.file_digest(str(p), "git") == "ce013625030ba8dba906f756967f9e9ca394464a"    # git hash-object
    assert speech.file_digest(str(p), "sha256") == hashlib.sha256(b"hello\n").hexdigest()


def test_the_pinned_model_list_is_complete():
    paths = [f[0] for f in speech.MODEL_FILES]
    assert len(paths) == len(set(paths))
    for name in ("duration_predictor", "text_encoder", "vector_estimator", "vocoder"):
        assert f"onnx/{name}.onnx" in paths
    assert {f"voice_styles/{s}.json" for s in speech.STYLES} <= set(paths)
    assert "LICENSE" in paths                                   # 모델의 사용 조건(OpenRAIL-M)이 모델 옆에 남게
    assert len(speech.MODEL_REV) == 40
    for _, size, kind, value in speech.MODEL_FILES:
        assert size > 0 and len(value) == (64 if kind == "sha256" else 40)
    assert 380e6 < sum(f[1] for f in speech.MODEL_FILES) < 420e6     # 사람에게 "약 400 MB" 라고 알림


def _fake_files(contents: dict) -> tuple:
    out = []
    for path, data in contents.items():
        kind = "sha256" if path.endswith(".onnx") else "git"
        h = hashlib.sha256(data) if kind == "sha256" else hashlib.sha1(b"blob %d\0" % len(data) + data)
        out.append((path, len(data), kind, h.hexdigest()))
    return tuple(out)


class Opener:
    def __init__(self, contents: dict):
        self.contents, self.calls = contents, []

    def __call__(self, url: str):
        self.calls.append(url)
        path = url.split(f"/resolve/{speech.MODEL_REV}/", 1)[1]
        return io.BytesIO(self.contents[path])


def test_fetch_checks_every_file_and_installs_only_a_complete_model(tmp_path):
    contents = {"LICENSE": b"license", "onnx/a.onnx": b"\x01" * 100, "voice_styles/F1.json": b"{}"}
    files = _fake_files(contents)
    dest = str(tmp_path / "voice")
    lines = []
    opener = Opener(contents)
    assert speech.fetch_model(dest, out=lines.append, opener=opener, files=files)
    assert all(u.startswith("https://huggingface.co/supertone-oss-archive/supertonic-3/resolve/") for u in opener.calls)
    assert open(os.path.join(dest, "onnx", "a.onnx"), "rb").read() == b"\x01" * 100
    assert not os.path.exists(dest + ".part") and any("100%" in x for x in lines)


def test_fetch_refuses_a_changed_file_and_keeps_the_old_model(tmp_path):
    good = {"LICENSE": b"license", "onnx/a.onnx": b"\x01" * 100}
    files = _fake_files(good)
    dest = str(tmp_path / "voice")
    bad = dict(good, **{"onnx/a.onnx": b"\x02" * 100})          # 같은 크기, 다른 내용
    lines = []
    assert not speech.fetch_model(dest, out=lines.append, opener=Opener(bad), files=files)
    assert not os.path.exists(dest)
    assert any("not the expected file" in x for x in lines)
    # 다시 받으면 이미 맞게 받은 파일은 건너뛰고 나머지만 받음
    opener = Opener(good)
    assert speech.fetch_model(dest, out=lines.append, opener=opener, files=files)
    assert [u.rsplit("/", 1)[1] for u in opener.calls] == ["a.onnx"]


def test_check_model_reports_missing_and_changed_files(tmp_path):
    folder = tmp_path / "m"
    assert set(speech.check_model(str(folder))) == {f[0] for f in speech.MODEL_FILES}
    s = Speech(folder=str(folder))
    assert s.info()["state"] == "missing" and s.info()["ready"] is False
    assert s.wav("hello") is None
    assert Speech(enabled=False, folder=str(folder)).info() == {
        "ready": False, "state": "off", "engine": "Supertonic 3", "styles": list(speech.STYLES), "style": "F1"}


# ---------------------------------------------------------------------------
# 글 다듬기
def test_speakable_text_and_language():
    assert speech.speakable("**책상 조명**을 켰어요 💡 https://x.example/a") == "책상 조명 을 켰어요"
    assert speech.speakable("# Done\n- desk_lamp: on") == "Done - desk lamp: on"
    assert speech.speakable("거실 · 침실") == "거실 , 침실"
    assert speech.language_of("Desk lamp 켰어요") == "ko" and speech.language_of("Desk lamp is on") == "en"
    assert len(speech.speakable("가" * 5000)) == speech.TEXT_MAX


def test_chunks_split_at_sentences_and_never_exceed_the_limit():
    text = "첫 문장이에요. 두 번째 문장이에요! 세 번째인가요? " + "아주 긴 말 " * 40
    parts = speech.chunks(text, 30)
    assert all(0 < len(p) <= 30 for p in parts)
    assert "".join(p.replace(" ", "") for p in parts) == text.replace(" ", "")
    assert speech.chunks("Short one.", 300) == ["Short one."]


def test_wav_bytes_is_16_bit_mono():
    data = speech.wav_bytes([0.0, 0.5, -2.0, 1.0], 44100)
    with wave.open(io.BytesIO(data)) as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()) == (1, 2, 44100, 4)
        frames = w.readframes(4)
    assert int.from_bytes(frames[4:6], "little", signed=True) == -32767           # 넘친 값은 잘림


# ---------------------------------------------------------------------------
# 엔진: 입출력 이름이 Supertonic 3 와 같은 작은 모델로 순서만 확인
def _tiny_model(folder):
    onnx = pytest.importorskip("onnx")
    from onnx import TensorProto, helper

    os.makedirs(folder / "onnx")
    os.makedirs(folder / "voice_styles")
    f32, i64 = TensorProto.FLOAT, TensorProto.INT64

    def save(name, nodes, inputs, outputs, inits=()):
        g = helper.make_graph(nodes, name, inputs, outputs, list(inits))
        m = helper.make_model(g, opset_imports=[helper.make_opsetid("", 17)])
        m.ir_version = 8
        onnx.save(m, str(folder / "onnx" / f"{name}.onnx"))

    vi = helper.make_tensor_value_info
    text = [vi("text_ids", i64, [1, None]), vi("text_mask", f32, [1, 1, None])]
    # 글자 하나에 0.05초
    save("duration_predictor",
         [helper.make_node("ReduceSum", ["text_mask", "axes"], ["s"], keepdims=0),
          helper.make_node("Mul", ["s", "per"], ["duration"])],
         text + [vi("style_dp", f32, [1, 2, 2])], [vi("duration", f32, [1])],
         [helper.make_tensor("axes", i64, [2], [1, 2]), helper.make_tensor("per", f32, [], [0.05])])
    save("text_encoder", [helper.make_node("Identity", ["text_mask"], ["text_emb"])],
         text + [vi("style_ttl", f32, [1, 2, 3])], [vi("text_emb", f32, [1, 1, None])])
    save("vector_estimator", [helper.make_node("Mul", ["noisy_latent", "half"], ["denoised"])],
         [vi("noisy_latent", f32, [1, 16, None]), vi("text_emb", f32, [1, 1, None]), vi("style_ttl", f32, [1, 2, 3]),
          vi("text_mask", f32, [1, 1, None]), vi("latent_mask", f32, [1, 1, None]),
          vi("current_step", f32, [1]), vi("total_step", f32, [1])],
         [vi("denoised", f32, [1, 16, None])], [helper.make_tensor("half", f32, [], [0.5])])
    save("vocoder", [helper.make_node("Flatten", ["latent"], ["wav"], axis=1)],
         [vi("latent", f32, [1, 16, None])], [vi("wav", f32, [1, None])])
    (folder / "onnx" / "tts.json").write_text(json.dumps(
        {"ae": {"sample_rate": 1000, "base_chunk_size": 4}, "ttl": {"chunk_compress_factor": 2, "latent_dim": 8}}))
    (folder / "onnx" / "unicode_indexer.json").write_text(json.dumps(
        [cp % 300 if cp < 0x3000 else -1 for cp in range(0x10000)]))
    for s in ("F1", "M1"):
        (folder / "voice_styles" / f"{s}.json").write_text(json.dumps(
            {"style_ttl": {"dims": [1, 2, 3], "data": [0.1] * 6}, "style_dp": {"dims": [1, 2, 2], "data": [0.2] * 4}}))


def test_engine_runs_the_four_models_in_order(tmp_path):
    pytest.importorskip("onnxruntime")
    folder = tmp_path / "tiny"
    _tiny_model(folder)
    eng = speech.Engine(str(folder))
    one, rate = eng.synth("불을 켰어요.", "ko", "F1", steps=3, speed=1.0, seed=1)
    assert rate == 1000
    # <ko>불을 켰어요.</ko> 를 NFKD 로 풀면 글자가 늘어남. 글자당 0.05초, 1000 Hz
    ids, _ = eng._ids("불을 켰어요.", "ko")
    assert len(one) == int(ids.shape[1] * 0.05 * 1000)
    again, _ = eng.synth("불을 켰어요.", "ko", "F1", steps=3, speed=1.0, seed=1)
    assert (one == again).all()                                   # 같은 씨앗이면 같은 소리
    long, _ = eng.synth("첫 문장. " * 40, "ko", "M1", steps=2, seed=1)
    assert len(long) > 3 * len(one)                               # 120자 넘으면 나눠 읽고 사이에 쉼
    assert abs(float(abs(one).max())) <= 1.0


def test_speech_loads_once_caches_and_survives_a_broken_model(tmp_path):
    made = []

    class FakeEngine:
        def __init__(self, folder):
            made.append(folder)
            self.calls = []

        def synth(self, text, lang, style, steps, speed, seed):
            self.calls.append((text, lang, style))
            return [0.1] * 10, 8000

    s = Speech(folder=str(tmp_path), engine_factory=FakeEngine, style="M2")
    s._present = lambda: True
    assert s.info()["ready"] is True and s.info()["style"] == "M2"
    a = s.wav("Desk lamp is on.")
    b = s.wav("Desk lamp is on.")
    # 처음 읽을 때 짧게 한 번 읽어 봄("Hi."), 두 번째는 기억해 둔 것
    assert a == b and len(made) == 1 and s._engine.calls == [("Hi.", "en", "M2"), ("Desk lamp is on.", "en", "M2")]
    s.wav("책상 조명을 켰어요.", "F3")
    s.wav("x", "nope")
    assert s._engine.calls[2:] == [("책상 조명을 켰어요.", "ko", "F3"), ("x", "en", "M2")]
    for i in range(speech.CACHE_MAX + 5):
        s.wav(f"line {i}")
    assert len(s._cache) == speech.CACHE_MAX

    def broken(folder):
        raise RuntimeError("bad file")

    t = Speech(folder=str(tmp_path), engine_factory=broken)
    t._present = lambda: True
    assert t.wav("hello") is None and t.info()["state"] == "broken" and t.info()["ready"] is False

    class Mute(FakeEngine):                    # 읽히기는 하는데 소리를 못 만듦 → 쓰지 않음
        def synth(self, *a):
            raise ValueError("bad shape")

    u = Speech(folder=str(tmp_path), engine_factory=Mute)
    u._present = lambda: True
    assert u.wav("hello") is None and u.info()["state"] == "broken" and u._engine is None


def test_prefetch_reads_new_replies_ahead_in_the_last_chosen_voice(tmp_path):
    import threading

    gate = threading.Event()

    class SlowEngine:
        def __init__(self, folder):
            self.calls = []

        def synth(self, text, lang, style, steps, speed, seed):
            if text != "Hi.":
                gate.wait(5)
            self.calls.append((text, style))
            return [0.1] * 10, 8000

    s = Speech(folder=str(tmp_path), engine_factory=SlowEngine, style="F1")
    s._present = lambda: False
    assert s.prefetch("Desk lamp is on.") is False             # 모델이 없으면 하지 않음
    s._present = lambda: True
    assert s.prefetch("") is False and s.prefetch("**  **") is False
    s.wav("hello", "M3")                                       # 폰이 고른 목소리를 기억
    gate.set()
    assert s.prefetch("Desk lamp is on.") is True
    s._todo.join()
    assert s._engine.calls[-1] == ("Desk lamp is on.", "M3")
    n = len(s._engine.calls)
    assert s.wav("Desk lamp is on.", "M3") is not None and len(s._engine.calls) == n   # 기억해 둔 소리를 바로 줌

    # 엔진이 바쁘면 줄은 PREFETCH_MAX 까지만, 넘치는 것은 버림 (막히지 않음)
    gate.clear()
    took = [s.prefetch(f"reply {i}") for i in range(speech.PREFETCH_MAX + 3)]
    assert took.count(True) <= speech.PREFETCH_MAX + 1 and took[-1] is False
    gate.set()
    s._todo.join()

    off = Speech(enabled=False, folder=str(tmp_path), engine_factory=SlowEngine)
    off._present = lambda: True
    assert off.prefetch("Desk lamp is on.") is False


def test_speech_threads(monkeypatch):
    monkeypatch.setenv("COMPANION_SPEECH_THREADS", "2")
    assert speech.speech_threads() == 2
    for bad in ("0", "x", "999"):
        monkeypatch.setenv("COMPANION_SPEECH_THREADS", bad)
        assert 1 <= speech.speech_threads() <= 4


# ---------------------------------------------------------------------------
# 창구
def _with_fake_voice(gate):
    class FakeEngine:
        def __init__(self, folder):
            self.read = []

        def synth(self, text, lang, style, steps, speed, seed):
            self.read.append((text, style))
            return [0.25] * 400, 16000

    sp = gate.speech
    sp._factory = FakeEngine
    sp._present = lambda: True
    return sp


def test_phone_reads_only_the_executives_replies(pgate):  # noqa: F811
    status, data = pgate.request("GET", "/api/speech?sample=1")
    assert status == 401
    pgate.pair()
    store = pgate.gate.store
    said = store.add_talk("said", "turn on the desk lamp", via="voice")
    reply = store.add_talk("reply", "**Desk lamp** is on.")
    # 모델이 없으면 503 과 그 까닭 (폰은 아이폰 목소리로 읽음)
    status, data = pgate.request("GET", f"/api/speech?n={reply['n']}")
    assert status == 503 and data["code"] == "speech_unavailable" and data["state"] == "missing"
    status, state = pgate.request("GET", "/api/state")
    assert state["speech"]["ready"] is False and state["speech"]["state"] == "missing"

    sp = _with_fake_voice(pgate.gate)
    status, state = pgate.request("GET", "/api/state")
    assert state["speech"] == {"ready": True, "state": "ready", "engine": "Supertonic 3",
                               "styles": list(speech.STYLES), "style": "F1"}
    status, data = pgate.request("GET", f"/api/speech?n={reply['n']}&style=M3")
    assert status == 200 and data[:4] == b"RIFF"
    with wave.open(io.BytesIO(data)) as w:
        assert w.getframerate() == 16000 and w.getnframes() == 400
    assert sp._engine.read == [("Hi.", "F1"), ("Desk lamp is on.", "M3")]       # 처음 읽을 때 짧은 시험 읽기 하나
    # 사람의 말, 없는 번호, 아무 글은 읽지 않음
    assert pgate.request("GET", f"/api/speech?n={said['n']}")[0] == 404
    assert pgate.request("GET", "/api/speech?n=999999")[0] == 404
    assert pgate.request("GET", "/api/speech?text=hello")[0] == 400
    assert pgate.request("GET", f"/api/speech?n={reply['n']}&style=../../etc")[0] == 400
    # 목소리 고르기용 인사말
    status, data = pgate.request("GET", "/api/speech?sample=1&lang=ko&style=F2")
    assert status == 200 and sp._engine.read[-1] == (speech.SAMPLES["ko"], "F2")
    assert pgate.said == []                                       # 소리 듣기는 행정에게 아무것도 보내지 않음

    # 폰에서 말로 물은 것의 대답은 나오자마자 맥미니가 미리 읽어 둠 (폰이 마지막에 고른 목소리 F2 로)
    n_read = len(sp._engine.read)
    store.add_talk("reply", "Scene 1 reply.")                                     # 아무도 말로 묻지 않은 대답(데모 장면 등)
    store.add_talk("said", "turn off the hall light", via="phone")                # 폰에서 친 글의 대답은 폰이 소리로 읽지 않음
    store.add_talk("reply", "Typed reply.")
    sp._todo.join()
    assert len(sp._engine.read) == n_read
    store.add_talk("said", "turn off the hall light", via="voice")
    later = store.add_talk("reply", "Hall light is off.")
    store.add_talk("reply", "And one more thing.")                               # 말로 물은 뒤 첫 대답만
    sp._todo.join()
    assert sp._engine.read[n_read:] == [("Hall light is off.", "F2")]
    status, data = pgate.request("GET", f"/api/speech?n={later['n']}&style=F2")
    assert status == 200 and len(sp._engine.read) == n_read + 1                    # 다시 읽지 않고 기억해 둔 것


def test_voice_check_scores_characters_not_spacing():
    """CI 의 목소리 검사(tools/voice_check.py)는 띄어쓰기와 부호를 세지 않고 글자만 견줌"""
    import importlib.util

    path = os.path.join(os.path.dirname(__file__), "..", "tools", "voice_check.py")
    spec = importlib.util.spec_from_file_location("voice_check_tool", path)
    vc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vc)
    assert vc.cer("안녕하세요, 이온이에요.", "안녕하세요 이온이에요") == 0
    assert vc.cer("거실 불", "거실불") == 0
    assert vc.cer("abcd", "abxd") == 0.25
    assert vc.cer("abcd", "") == 1
    assert all(lang in ("ko", "en") and style in speech.STYLES for lang, style, _ in vc.CASES)
    assert any(len(text) > 120 for lang, _, text in vc.CASES if lang == "ko"), "one Korean case must be chunked"
    assert vc.main(["--dir", os.path.join(os.path.dirname(__file__), "no-such-model"), "--out", "/tmp/x"]) == 2


def test_louder_brings_quiet_speech_up_but_not_noise():
    import numpy as np

    quiet = np.array([0.0, 0.1, -0.2, 0.05], dtype=np.float32)
    up = speech.louder(quiet)
    assert abs(float(np.abs(up).max()) - 0.8) < 1e-6
    assert float(np.abs(speech.louder(np.array([0.01, -0.01]))).max()) <= 0.04 + 1e-6     # 4배까지만
    assert not speech.louder(np.zeros(5)).any()
    assert speech.louder([]).size == 0
