"""행정의 대답을 이 컴퓨터 안에서 소리로 만듭니다 (Supertonic 3, ONNX Runtime, CPU).

    python -m companion voice-model fetch      모델을 받습니다 (약 400 MB, 한 번만). 정해 둔 판만, 파일마다 SHA 를 확인
    python -m companion voice-model check      받아 둔 모델이 온전한지

- 대답 글은 이 컴퓨터 밖으로 나가지 않습니다. 모델을 받은 뒤로는 인터넷이 필요 없습니다.
- 앱과 폰은 대답의 번호(n)만 보냅니다. 기록에 있는 행정의 대답만 읽을 수 있고, 아무 글이나 읽게 할 수는 없습니다
  (목소리 고르기용 정해진 인사말 하나는 예외).
- 모델이나 onnxruntime 이 없으면 ready 가 거짓이고, 폰은 아이폰 안의 목소리로 읽습니다.
- 소리 만들기는 한 번에 하나씩(잠금). 같은 대답을 다시 달라고 하면 기억해 둔 것을 줍니다.

모델 Supertonic 3 는 Supertone 이 공개한 것으로, 코드는 MIT, 모델 파일은 OpenRAIL-M 입니다 (받은 폴더의 LICENSE).
아래 Engine 의 글 다듬기, 나누기, 추론 순서는 supertone-inc/supertonic 의 py/helper.py (MIT, Copyright (c) 2025
Supertone Inc.) 를 옮겨 와 줄인 것입니다.
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import queue
import re
import shutil
import threading
import time
import unicodedata
import urllib.request
import wave
from collections import OrderedDict
from typing import Callable, Optional

log = logging.getLogger("companion.speech")

MODEL_NAME = "Supertonic 3"
MODEL_REPO = "supertone-oss-archive/supertonic-3"
MODEL_REV = "aafc6e32416a594460b32413efc49d7fe4ce6d46"
MODEL_URL = "https://huggingface.co/{repo}/resolve/{rev}/{path}"
DEFAULT_DIR = os.path.join("~", ".companion", "voice", "supertonic-3")
STYLES = ("F1", "F2", "F3", "F4", "F5", "M1", "M2", "M3", "M4", "M5")
TEXT_MAX = 1200
CACHE_MAX = 12
PREFETCH_MAX = 4          # 미리 읽을 대답 줄 (넘치면 버리고, 폰이 달라고 할 때 읽음)

# (경로, 크기, 방식, 값). 큰 파일은 Hugging Face 가 알려 주는 SHA-256, 작은 파일은 git 의 blob SHA-1
MODEL_FILES: tuple = (
    ("LICENSE", 15007, "git", "1e2cbe6cef94c8cdf3ed1fcebc0f5317ca7ad5a1"),
    ("onnx/tts.json", 8253, "git", "28575b0793c92607a0f0a292550df9bd17709a79"),
    ("onnx/unicode_indexer.json", 277676, "git", "3aaf4d33024aff0be455633c24b3636b3a810150"),
    ("onnx/duration_predictor.onnx", 3700147, "sha256", "c3eb91414d5ff8a7a239b7fe9e34e7e2bf8a8140d8375ffb14718b1c639325db"),
    ("onnx/text_encoder.onnx", 36416150, "sha256", "c7befd5ea8c3119769e8a6c1486c4edc6a3bc8365c67621c881bbb774b9902ff"),
    ("onnx/vector_estimator.onnx", 256534781, "sha256", "883ac868ea0275ef0e991524dc64f16b3c0376efd7c320af6b53f5b780d7c61c"),
    ("onnx/vocoder.onnx", 101424195, "sha256", "085de76dd8e8d5836d6ca66826601f615939218f90e519f70ee8a36ed2a4c4ba"),
    ("voice_styles/F1.json", 292046, "git", "421365f307ed1535d8da16845031d0e9fa3e60c5"),
    ("voice_styles/F2.json", 292423, "git", "b09a3a433df8a4856d1d7d64736a56ddf37a4ea3"),
    ("voice_styles/F3.json", 290794, "git", "a366f94c77c4b440404071f1a52bed3ccf83a5ff"),
    ("voice_styles/F4.json", 291808, "git", "39c78a52795320c6101b7eaf984c0e2352fbdc18"),
    ("voice_styles/F5.json", 291479, "git", "06983f8816ad00a8eeb7efd37a33d457587e16f8"),
    ("voice_styles/M1.json", 291748, "git", "bddfff85a7c4c140c11620bd7005d86681dccdac"),
    ("voice_styles/M2.json", 292055, "git", "602ff6c4d6d48cdb71c37461f7c175d71fe8b34b"),
    ("voice_styles/M3.json", 290198, "git", "000b60436b77619b933fdc33628ad737595e6794"),
    ("voice_styles/M4.json", 291522, "git", "aae253ae81185fa06a6469c3f1cdff04ed121ddf"),
    ("voice_styles/M5.json", 291469, "git", "0536b252698830f8536c077edcb94e1ce4768ab6"),
)

# 목소리 고르기 화면의 "들어 보기" 에서만 읽는 정해진 글
SAMPLES = {
    "ko": "안녕하세요, 이온이에요. 거실 불을 켜 드릴까요?",
    "en": "Hi, I'm Ion. Shall I turn on the living room light?",
}


def model_dir(configured: str = "") -> str:
    return os.path.abspath(os.path.expanduser(configured or DEFAULT_DIR))


# ---------------------------------------------------------------------------
# 받기와 확인
def file_digest(path: str, kind: str) -> str:
    """kind=sha256: 파일의 SHA-256. kind=git: git 이 그 파일에 매기는 blob SHA-1 ("blob <크기>\\0" + 내용)."""
    if kind == "sha256":
        h = hashlib.sha256()
    elif kind == "git":
        h = hashlib.sha1()
        h.update(b"blob %d\0" % os.path.getsize(path))
    else:
        raise ValueError(kind)
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def check_model(folder: str, deep: bool = True) -> list[str]:
    """모자라거나 다른 파일의 목록. 빈 목록이면 온전함. deep=False 는 크기만 봄 (켤 때마다 400 MB 를 읽지 않게)."""
    bad = []
    for path, size, kind, value in MODEL_FILES:
        full = os.path.join(folder, path)
        if not os.path.isfile(full) or os.path.getsize(full) != size:
            bad.append(path)
        elif deep and file_digest(full, kind) != value:
            bad.append(path)
    return bad


def fetch_model(folder: str, out: Callable[[str], None] = print,
                opener: Optional[Callable] = None, files: tuple = MODEL_FILES) -> bool:
    """정해 둔 판의 파일을 받아 확인한 뒤 folder 로 옮깁니다. 이미 온전하면 받지 않습니다.

    받는 동안은 옆의 .part 폴더에 두고, 전부 맞을 때만 이름을 바꿔 넣습니다 (중간에 끊겨도 반쯤 받은 모델이 쓰이지 않게).
    """
    folder = os.path.abspath(folder)
    if os.path.isdir(folder) and not check_model(folder):
        out(f"The voice model is already in {folder}.")
        return True
    if opener is None:
        opener = _https_opener()
    part = folder + ".part"
    os.makedirs(part, exist_ok=True)
    total = sum(f[1] for f in files)
    done = 0
    for path, size, kind, value in files:
        dest = os.path.join(part, path)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        if not (os.path.isfile(dest) and os.path.getsize(dest) == size and file_digest(dest, kind) == value):
            url = MODEL_URL.format(repo=MODEL_REPO, rev=MODEL_REV, path=path)
            out(f"  {path} ({size / 1e6:.1f} MB)")
            tmp = dest + ".tmp"
            with opener(url) as resp, open(tmp, "wb") as f:
                shutil.copyfileobj(resp, f, 1 << 20)
            got = file_digest(tmp, kind) if os.path.getsize(tmp) == size else "size %d" % os.path.getsize(tmp)
            if got != value:
                os.remove(tmp)
                out(f"Problem: {path} is not the expected file ({kind} {got}, expected {value}). Nothing was installed.")
                return False
            os.replace(tmp, dest)
        done += size
        out(f"  {done * 100 // total}%")
    old = folder + ".old"
    if os.path.isdir(folder):
        shutil.rmtree(old, ignore_errors=True)
        os.replace(folder, old)
    os.replace(part, folder)
    shutil.rmtree(old, ignore_errors=True)
    out(f"The voice model ({MODEL_NAME}) is in {folder}.")
    return True


def _https_opener():
    from ..certs import https_context

    ctx = https_context()
    handler = urllib.request.HTTPSHandler(context=ctx) if ctx is not None else urllib.request.HTTPSHandler()
    o = urllib.request.build_opener(handler)
    o.addheaders = [("User-Agent", "CompAnIon-voice-model/1")]
    return lambda url: o.open(url, timeout=60)


# ---------------------------------------------------------------------------
# 글 다듬기 (어느 엔진이든 같은 규칙)
_EMOJI = re.compile("[\U0001f300-\U0001faff☀-➿\U0001f1e6-\U0001f1ff]+")
_HANGUL = re.compile("[가-힣]")


def language_of(text: str) -> str:
    return "ko" if _HANGUL.search(text) else "en"


def speakable(text: str) -> str:
    """읽기 좋게: 주소, 마크다운 기호, 이모지를 빼고 빈칸을 정리합니다."""
    s = re.sub(r"https?://\S+", " ", text)
    s = _EMOJI.sub(" ", s)
    s = re.sub(r"[*_`#>|~\[\]/\\]+", " ", s)
    s = s.replace("·", ", ")
    s = re.sub(r"\s+", " ", s).strip()
    return s[:TEXT_MAX]


def chunks(text: str, max_len: int) -> list[str]:
    """문장 끝에서 나눠 max_len 글자 안쪽 덩어리로 (supertonic helper.chunk_text 를 줄인 것)."""
    out: list[str] = []
    cur = ""
    for sentence in re.split(r"(?<=[.!?。…])\s+", text.strip()):
        while len(sentence) > max_len:                 # 마침표 없이 긴 문장은 빈칸에서 자름
            cut = sentence.rfind(" ", 0, max_len)
            cut = cut if cut > 0 else max_len
            if cur:
                out.append(cur)
                cur = ""
            out.append(sentence[:cut].strip())
            sentence = sentence[cut:].strip()
        if not sentence:
            continue
        if len(cur) + len(sentence) + 1 <= max_len:
            cur = f"{cur} {sentence}".strip()
        else:
            if cur:
                out.append(cur)
            cur = sentence
    if cur:
        out.append(cur)
    return out


def louder(samples, peak: float = 0.8, most: float = 4.0):
    """모델이 내는 소리는 작은 편(가장 큰 값 0.25 안팎)이라, 폰 스피커에서 잘 들리게 가장 큰 값을 0.8 로 맞춤 (최대 4배)"""
    import numpy as np

    x = np.asarray(samples, dtype=np.float32).reshape(-1)
    top = float(np.abs(x).max()) if x.size else 0.0
    if top <= 1e-6:
        return x
    return x * min(most, peak / top)


def wav_bytes(samples, rate: int) -> bytes:
    """float(-1..1) 소리를 16비트 모노 WAV 로."""
    import numpy as np

    pcm = (np.clip(np.asarray(samples, dtype=np.float32).reshape(-1), -1.0, 1.0) * 32767.0).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(rate))
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 엔진 (Supertonic 3 의 ONNX 네 개)
def speech_threads() -> int:
    """소리 만들기에 쓸 CPU 스레드 수. COMPANION_SPEECH_THREADS 로 바꿀 수 있음 (기본: 코어 수, 많아야 4)"""
    try:
        n = int(os.environ.get("COMPANION_SPEECH_THREADS", "0"))
    except ValueError:
        n = 0
    return n if 1 <= n <= 64 else max(1, min(4, os.cpu_count() or 1))


class Engine:
    def __init__(self, folder: str):
        import numpy as np
        import onnxruntime as ort

        self.np = np
        with open(os.path.join(folder, "onnx", "tts.json"), encoding="utf-8") as f:
            cfg = json.load(f)
        with open(os.path.join(folder, "onnx", "unicode_indexer.json"), encoding="utf-8") as f:
            self.indexer = json.load(f)
        self.rate = int(cfg["ae"]["sample_rate"])
        self.base_chunk = int(cfg["ae"]["base_chunk_size"])
        self.compress = int(cfg["ttl"]["chunk_compress_factor"])
        self.ldim = int(cfg["ttl"]["latent_dim"])
        opts = ort.SessionOptions()
        opts.log_severity_level = 3
        # 맥미니에는 다른 서비스도 돕니다. 스레드를 몇 개로 두고, 기다리는 스레드가 CPU 를 돌며 쥐고 있지 않게(spinning 끔).
        # (CI 의 맥 러너에서 시뮬레이터와 함께 돌 때 짧은 문장 하나가 4분 걸렸음)
        opts.intra_op_num_threads = speech_threads()
        opts.inter_op_num_threads = 1
        opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
        opts.add_session_config_entry("session.inter_op.allow_spinning", "0")

        def load(name):
            return ort.InferenceSession(os.path.join(folder, "onnx", name), sess_options=opts,
                                        providers=["CPUExecutionProvider"])

        self.dp = load("duration_predictor.onnx")
        self.enc = load("text_encoder.onnx")
        self.est = load("vector_estimator.onnx")
        self.voc = load("vocoder.onnx")
        self.folder = folder
        self.styles: dict = {}

    def style(self, name: str):
        if name not in self.styles:
            np = self.np
            with open(os.path.join(self.folder, "voice_styles", f"{name}.json"), encoding="utf-8") as f:
                raw = json.load(f)
            ttl = np.array(raw["style_ttl"]["data"], dtype=np.float32).reshape(raw["style_ttl"]["dims"])
            dp = np.array(raw["style_dp"]["data"], dtype=np.float32).reshape(raw["style_dp"]["dims"])
            self.styles[name] = (ttl, dp)
        return self.styles[name]

    def _ids(self, text: str, lang: str):
        np = self.np
        t = unicodedata.normalize("NFKD", text)
        for a, b in (("–", "-"), ("—", "-"), ("“", '"'), ("”", '"'), ("‘", "'"),
                     ("’", "'"), ("`", "'"), ("@", " at ")):
            t = t.replace(a, b)
        t = re.sub(r" ([,.!?;:])", r"\1", t)
        t = re.sub(r"\s+", " ", t).strip()
        if not re.search(r"[.!?;:,'\"')\]}…。」』】〉》›»]$", t):
            t += "."
        t = f"<{lang}>{t}</{lang}>"
        ids = []
        for ch in t:
            cp = ord(ch)
            if cp < len(self.indexer) and self.indexer[cp] is not None and self.indexer[cp] >= 0:
                ids.append(self.indexer[cp])
        arr = np.array([ids], dtype=np.int64)
        mask = np.ones((1, 1, len(ids)), dtype=np.float32)
        return arr, mask

    def _one(self, text: str, lang: str, style, steps: int, speed: float, rng):
        np = self.np
        ttl, dp_style = style
        ids, mask = self._ids(text, lang)
        dur, *_ = self.dp.run(None, {"text_ids": ids, "style_dp": dp_style, "text_mask": mask})
        dur = dur / speed
        emb, *_ = self.enc.run(None, {"text_ids": ids, "style_ttl": ttl, "text_mask": mask})
        wav_len = (dur * self.rate).astype(np.int64)
        size = self.base_chunk * self.compress
        latent_len = int((wav_len.max() + size - 1) // size)
        latent_mask = (np.arange(latent_len) < ((wav_len + size - 1) // size)[:, None]).astype(np.float32)
        latent_mask = latent_mask.reshape(1, 1, latent_len)
        xt = rng.standard_normal((1, self.ldim * self.compress, latent_len)).astype(np.float32) * latent_mask
        total = np.array([steps], dtype=np.float32)
        for step in range(steps):
            xt, *_ = self.est.run(None, {"noisy_latent": xt, "text_emb": emb, "style_ttl": ttl, "text_mask": mask,
                                         "latent_mask": latent_mask,
                                         "current_step": np.array([step], dtype=np.float32), "total_step": total})
        wav, *_ = self.voc.run(None, {"latent": xt})
        n = int(min(wav.shape[-1], wav_len[0]))
        return wav.reshape(-1)[:n]

    def synth(self, text: str, lang: str, style: str, steps: int = 8, speed: float = 1.05, seed: int = 0):
        np = self.np
        rng = np.random.default_rng(seed)
        gap = np.zeros(int(0.25 * self.rate), dtype=np.float32)
        parts = []
        for piece in chunks(text, 120 if lang in ("ko", "ja") else 300):
            if parts:
                parts.append(gap)
            parts.append(self._one(piece, lang, self.style(style), steps, speed, rng))
        return (np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)), self.rate


# ---------------------------------------------------------------------------
class Speech:
    """앱 창구가 쓰는 목소리. 모델을 처음 쓸 때(또는 warm) 한 번 읽고 계속 들고 있습니다."""

    def __init__(self, enabled: bool = True, folder: str = "", style: str = "F1", steps: int = 8, speed: float = 1.05,
                 engine_factory: Optional[Callable[[str], object]] = None):
        self.enabled = enabled
        self.folder = model_dir(folder)
        self.default_style = style if style in STYLES else "F1"
        self.steps, self.speed = steps, speed
        self._factory = engine_factory or Engine
        self._engine = None
        self._state = "off" if not enabled else "idle"
        self._why = ""
        self._lock = threading.Lock()          # 엔진 읽기와 소리 만들기를 하나씩
        self._cache: "OrderedDict[tuple, bytes]" = OrderedDict()
        self._last_style = self.default_style  # 폰이 마지막으로 고른 목소리. 미리 읽기가 씀
        self._todo: "queue.Queue[str]" = queue.Queue(maxsize=PREFETCH_MAX)
        self._worker: Optional[threading.Thread] = None
        self._worker_lock = threading.Lock()

    @classmethod
    def from_config(cls, cfg) -> "Speech":
        s = cfg.speech
        folder = cfg.resolve(s.model_dir) if s.model_dir else ""
        return cls(enabled=s.enabled, folder=folder, style=s.style, steps=s.steps, speed=s.speed)

    # 상태 ------------------------------------------------------------------
    def info(self) -> dict:
        state = self._state
        if state == "idle":
            state = "ready" if self._present() else "missing"
        return {"ready": state in ("ready", "loading"), "state": state, "engine": MODEL_NAME,
                "styles": list(STYLES), "style": self.default_style}

    def _present(self) -> bool:
        return os.path.isdir(self.folder) and not check_model(self.folder, deep=False)

    def warm(self) -> None:
        """모델이 있으면 뒤에서 미리 읽어 둡니다 (첫 대답이 늦지 않게)."""
        if self.enabled and self._present():
            threading.Thread(target=self._load, name="speech-warm", daemon=True).start()

    def _load(self):
        with self._lock:
            if self._engine is not None or self._state == "broken":
                return self._engine
            if not self._present():
                self._state = "missing"
                return None
            self._state = "loading"
            t0 = time.monotonic()
            try:
                self._engine = self._factory(self.folder)
            except ImportError as e:
                self._state, self._why = "broken", f"onnxruntime is missing ({e})"
            except Exception as e:                 # 망가진 파일 등: 알리고 아이폰 목소리로 넘어가게
                self._state, self._why = "broken", str(e)[:200]
            else:
                loaded = time.monotonic() - t0
                t1 = time.monotonic()
                try:                                   # 한 번 짧게 읽어 봄: 첫 대답이 늦지 않게, 그리고 이 컴퓨터의 속도를 기록
                    self._engine.synth("Hi.", "en", self.default_style, 2, self.speed, 0)
                except Exception as e:                 # noqa: BLE001  읽기가 안 되면 쓰지 않음
                    self._engine, self._state, self._why = None, "broken", f"test read failed: {str(e)[:180]}"
                else:
                    self._state = "ready"
                    log.info("voice model ready in %.1fs (test read %.2fs, %d threads)", loaded,
                             time.monotonic() - t1, speech_threads())
            if self._state == "broken":
                log.warning("voice model not usable: %s", self._why)
            return self._engine

    # 만들기 ----------------------------------------------------------------
    def wav(self, text: str, style: str = "") -> Optional[bytes]:
        """읽을 글을 WAV 로. 쓸 수 없으면 None. 막히는 일이라 asyncio 에서는 to_thread 로 부릅니다."""
        if not self.enabled:
            return None
        clean = speakable(text)
        if not clean:
            return None
        if style in STYLES:
            self._last_style = style
        else:
            style = self.default_style
        key = (clean, style)
        with self._lock:
            hit = self._cache.get(key)
            if hit is not None:
                self._cache.move_to_end(key)
                return hit
        engine = self._engine or self._load()
        if engine is None:
            return None
        seed = int.from_bytes(hashlib.sha256(f"{style}|{clean}".encode()).digest()[:4], "big")
        with self._lock:
            hit = self._cache.get(key)
            if hit is not None:
                return hit
            t0 = time.monotonic()
            samples, rate = engine.synth(clean, language_of(clean), style, self.steps, self.speed, seed)
            data = wav_bytes(louder(samples), rate)
            log.info("voice: %d chars in %.2fs", len(clean), time.monotonic() - t0)
            self._cache[key] = data
            while len(self._cache) > CACHE_MAX:
                self._cache.popitem(last=False)
        return data

    # 미리 읽기 ------------------------------------------------------------
    def prefetch(self, text: str) -> bool:
        """행정의 새 대답을 뒤에서 미리 읽어 기억해 둡니다. 폰이 곧 /api/speech 로 달라고 할 때 바로 줄 수 있게.
        모델이 없거나 줄이 차 있으면 하지 않고 False (그때는 폰이 달라고 할 때 읽음). 막히지 않습니다."""
        if not self.enabled or not speakable(text) or not self.info()["ready"]:
            return False
        try:
            self._todo.put_nowait(text)
        except queue.Full:
            return False
        with self._worker_lock:
            if self._worker is None or not self._worker.is_alive():
                self._worker = threading.Thread(target=self._prefetch_loop, name="speech-prefetch", daemon=True)
                self._worker.start()
        return True

    def _prefetch_loop(self) -> None:
        while True:
            text = self._todo.get()
            try:
                self.wav(text, self._last_style)
            except Exception:                      # noqa: BLE001  미리 읽기가 실패해도 창구는 그대로
                log.exception("voice prefetch failed")
            finally:
                self._todo.task_done()
