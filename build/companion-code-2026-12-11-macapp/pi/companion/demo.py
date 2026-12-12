"""보드 없이 돌리는 데모: 화면에 장면을 차례로 보여 줍니다.

    python -m companion demo            # 브라우저에서 http://127.0.0.1:8080 을 열면 됩니다

판사 칩 자리에는 시뮬레이터가, 카메라와 사람 자리에는 이 파일의 연출자(Director)가 들어갑니다. 허브, 감사,
행정, 화면은 제품과 같은 코드가 돕니다. 화면 구석에 SIM 이라고 뜨는 것은 판사 칩이 대역이라는 표시입니다.

용도는 둘입니다. 보드가 오기 전에 화면과 흐름을 눈으로 확인하는 것, 그리고 발표 연습. 여기서 보이는 차단
시간 같은 숫자는 흉내 낸 것이라 실험 수치로 쓰면 안 됩니다.

행정의 머리: API 키가 없으면 정해진 말만 알아듣는 대역입니다. 시작할 때 키를 붙여 넣으면(또는 환경 변수,
맥 키체인에 넣어 둔 키) 사람이 하는 말은 진짜 모델이 답합니다. 장면이 하는 정해진 말은 그래도 대역이 답합니다.
그래야 장면이 같은 순서로 돌고, 장면이 모델 요금을 쓰지 않습니다(SceneAwareBrain).
"""

from __future__ import annotations

import threading
import time
from typing import Callable, Optional

from . import apikey
from .config import Config
from .runtime import Stack, judged_devices

OUTSIDE = "203.0.113.77"            # 문서용 주소 대역(RFC 5737). 실제 서버가 아닙니다
CLOUD = "198.51.100.10"
USUAL = {"camera": (5_800, 2_000), "fake_plug": (40, 30), "plug": (40, 30), "sensor": (40, 30)}
NEW_DEVICE_MAC = "02:00:00:00:3f:a2"   # 장면 5 의 새 기기 (판사 칩이 dev_3fa2 라고 부름)
NEW_DEVICE_PORT = 3                    # 판사 상자 출력 4 (칸 3). 데모 집에서 비어 있는 칸


def demo_config(base_dir: str, port: int = 8080, lang: str = "en", view: str = "auto") -> Config:
    """데모용 집: 카메라 둘, 가짜 감염 기기 하나, 플러그와 조명. 감사 주기는 보기 좋게 10초로 줄였습니다."""
    from .experiment.simrig import sim_config

    cfg = sim_config("separation", base_dir)
    cfg.audit.poll_interval_sec = 10.0
    cfg.audit.review_cooldown_sec = 30.0
    cfg.screen.port, cfg.screen.language, cfg.screen.view = port, lang, view
    cfg.executive.language = lang
    return cfg


def make_stack(cfg: Config, out: Callable[[str], None] = print, brain=None) -> Stack:
    """데모용 Stack. 판사 칩 시뮬레이터를 빌드할 수 없으면(C 컴파일러가 없는 노트북) 파이썬 대역으로 돕니다."""
    try:
        return Stack(cfg, brain=brain)
    except FileNotFoundError:
        cfg.judge.mode = "fake"
        out("Note: the judge chip simulator (judge_sim) could not be built, so the Python stand-in is used. The scenes are the same.")
        return Stack(cfg, brain=brain)


# ---- 행정의 머리: 키가 있으면 진짜 모델 ----

SCENE_STATUS = "What is the status?"
SCENE_LAMP = "Turn on the desk lamp."
SCENE_VIEW_CAMERA = "living"


def scene_view_line(cfg: Config) -> str:
    return f"Show me the {cfg.device_by_name(SCENE_VIEW_CAMERA).display}."


def scene_lines(cfg: Config) -> set:
    return {SCENE_STATUS, SCENE_LAMP, scene_view_line(cfg)}


class SceneAwareBrain:
    """장면의 정해진 말은 대역이, 그 밖의 말(앱, 화면 입력 칸)은 진짜 모델이 답합니다. 나머지는 진짜 모델에 넘깁니다."""

    def __init__(self, real, stand_in, lines: set):
        self.real, self.stand_in, self.lines = real, stand_in, set(lines)

    def respond(self, text: str, toolbox):
        if (text or "").strip() in self.lines:
            return self.stand_in.respond(text, toolbox)
        return self.real.respond(text, toolbox)

    def __getattr__(self, name):
        return getattr(self.real, name)


def real_brain(cfg: Config, key: str):
    """주어진 키로 만든 진짜 모델의 머리. 키는 환경 변수에 넣지 않습니다(데모가 띄우는 다른 프로그램에 새지 않게)."""
    import anthropic
    from .executive.brain import AnthropicBrain
    client = anthropic.Anthropic(api_key=key, timeout=cfg.executive.timeout_sec, max_retries=1)
    return AnthropicBrain(cfg, client=client)


def choose_key(no_key: bool, environ, interactive: bool, ask: Callable[[str], str], ask_yes: Callable[[str], bool],
               out: Callable[[str], None], kc_get=apikey.keychain_get, kc_put=apikey.keychain_put,
               kc_ready=apikey.keychain_available, check=apikey.check) -> tuple[str, str]:
    """데모가 쓸 키를 고릅니다: 환경 변수, 맥 키체인, 그래도 없으면 물어봄. (키, 어디서) 를 돌려주고, 못 쓰면 키는 빈 글."""
    if no_key:
        return "", "off"
    key = apikey.clean(environ.get("ANTHROPIC_API_KEY", ""))
    source = "environment" if apikey.looks_right(key) else ""
    if not source:
        key = kc_get()
        source = "keychain" if key else ""
    if not source:
        if not interactive:
            return "", "none"
        out("To talk with the real model, paste an Anthropic API key (console.anthropic.com > API keys). "
            "Or press Enter now and use Connect with OpenRouter in the app's Preferences: you only sign in, no key to copy.")
        key = apikey.clean(ask("Key (nothing shows while you paste), or just Enter: "))
        if not key:
            return "", "skipped"
        if not apikey.looks_right(key):
            out("That does not look like an Anthropic API key (it starts with sk-ant-). Using the stand-in.")
            return "", "bad"
        source = "typed"
    res = check(key)
    if res in ("rejected", "no_access", "sdk_missing"):
        out(apikey.RESULTS[res] + " Using the stand-in.")
        if source == "keychain":
            out("To remove the saved key: python -m companion demo --forget-key")
        return "", "refused"
    if res not in apikey.GOOD:
        out(apikey.RESULTS[res] + " The demo uses the key anyway and falls back to the stand-in while it fails.")
    if source == "typed" and kc_ready():
        if ask_yes("Save the key in this Mac's Keychain so the demo does not ask again? [Y/n] "):
            out("Saved in the Keychain (item: CompAnIon)." if kc_put(key)
                else "Could not save it in the Keychain, so the demo will ask again next time.")
    return key, source


def prepare(stack: Stack) -> None:
    """평소 통신을 깔고, 감사가 그것을 '평소'로 알게 합니다."""
    cfg = stack.cfg
    for d in judged_devices(cfg):
        tx, rx = USUAL.get(d.kind.value, (40, 30))
        stack.traffic.set_flow(d.name, CLOUD, tx, rx)
        if stack.audit is not None:
            for hour in range(24):
                stack.audit.collector.baseline.update(d.mac, hour, tx * 60.0)


class Director:
    """장면을 차례로 연출합니다. 사람(말하기, 버튼)과 기기의 통신을 흉내 냅니다."""

    def __init__(self, stack: Stack, out: Callable[[str], None] = print,
                 stop: Optional[threading.Event] = None, pace: float = 1.0):
        self.stack, self.out = stack, out
        self.stop = stop or threading.Event()
        self.pace = pace                     # 1 보다 작게 주면 빨리 넘어갑니다 (시험용)
        self.heard: list[tuple[str, dict]] = []
        self._audit_rounds = 0               # 감사가 판정을 한 바퀴 돌 때마다 하나씩 는다
        stack.tool.subscribe("judge.event", lambda t, p: self.heard.append((t, p)))
        stack.tool.subscribe("home.view", lambda t, p: self.heard.append((t, p)))
        stack.tool.subscribe("audit.health", self._on_audit_round)
        self._snap: dict = {}
        stack.tool.subscribe("state.snapshot", lambda t, p: setattr(self, "_snap", p))
        self._unplugged_at: Optional[float] = None    # 장면 5 의 새 기기를 뽑아 둔 때 (다음 바퀴에 빼기를 보여 줌)

    def _on_audit_round(self, topic: str, payload: dict) -> None:
        self._audit_rounds += 1

    # ---- 도구 ----
    def wait(self, sec: float) -> bool:
        """sec 초 기다립니다. 멈추라는 신호가 오면 True."""
        return self.stop.wait(sec * self.pace)

    def wait_for(self, what: str, device: str, timeout: float) -> bool:
        """판사 칩이 그 사건을 알릴 때까지 기다립니다 (what 은 사건 이름의 앞부분).

        timeout 은 실제 초입니다. 판사 칩과 감사는 pace 와 상관없이 제 속도로 돌기 때문입니다.
        """
        deadline = time.monotonic() + timeout
        seen = len(self.heard)
        while time.monotonic() < deadline and not self.stop.is_set():
            batch = self.heard[seen:]
            seen += len(batch)               # 보는 사이에 새로 온 것을 건너뛰지 않게, 본 만큼만 넘어간다
            for topic, p in batch:
                if topic == "judge.event" and p.get("device") == device and str(p.get("what", "")).startswith(what):
                    return True
            time.sleep(0.05)
        return False

    def wait_audit_round(self) -> bool:
        """감사의 다음 판정이 끝날 때까지 기다립니다. 멈추라는 신호가 오면 True.

        판사 칩 장면을 감사의 판정 직후에 시작하려고 씁니다. 아무 때나 시작하면 감사의 판정이 3초 안에
        끼어들어 감사가 먼저 끊는 날이 있어서, 무엇을 보여 주는 장면인지가 그때그때 달라집니다.
        """
        if self.stack.audit is None:
            return self.stop.is_set()
        seen = self._audit_rounds
        deadline = time.monotonic() + self.stack.cfg.audit.poll_interval_sec + 2
        while self._audit_rounds == seen and time.monotonic() < deadline:
            if self.stop.wait(0.05):
                return True
        return self.stop.is_set()

    def state_of(self, device: str) -> str:
        return self.stack.link.state_of(device).value

    def settle(self, device: str) -> None:
        """기기를 평소 상태로 되돌립니다: 끊겼으면 버튼으로 되살리고, 승인돼 있으면 길게 눌러 거둡니다."""
        if self.state_of(device) == "cut":
            self.stack.press_button()
            self.wait_for("restored_by_button", device, 3)
            self.wait(1.5)
        if self.state_of(device) == "approved":
            self.stack.press_button(long=True)
            self.wait_for("approval_revoked", device, 3)

    def label(self, name: str) -> str:
        return self.stack.cfg.device_by_name(name).display

    # ---- 장면 ----
    def scene_calm(self) -> None:
        self.out("Scene 1. An ordinary day: the person asks how things are and turns on a light.")
        self.stack.say(SCENE_STATUS)
        if self.wait(7):
            return
        self.stack.say(SCENE_LAMP)
        self.wait(6)

    def scene_view(self) -> None:
        cam = SCENE_VIEW_CAMERA
        self.out("Scene 2. Remote view: the executive can only ask. It opens only when the person presses the button.")
        self.stack.say(scene_view_line(self.stack.cfg))
        if not self.wait_for("approval_requested", cam, 5):
            return
        # 판사 칩은 요청 뒤 1초 안에 눌린 버튼을 받지 않는다 (요청과 동시에 눌리는 실수 방지).
        # 그래서 빨리 돌릴 때도 이만큼은 실제로 기다린다.
        if self.stop.wait(max(4 * self.pace, 1.3)):
            return
        self.stack.press_button()
        if not self.wait_for("approved_by_button", cam, 3):
            return                           # 승인이 안 났으면 영상도 열리지 않는다
        self.stack.traffic.set_flow(cam, "192.168.50.1", 220_000, 4_000, dport=554, inbound=True)
        self.wait(12)
        self.stack.traffic.set_flow(cam, "192.168.50.1", 0, 0, dport=554, inbound=True)
        self.out("        Done watching, so a long press on the button ends the approval.")
        self.settle(cam)
        self.wait(5)

    def scene_judge_cut(self) -> None:
        cam = "door"
        self.out("Scene 3. Camera video leaves for an unknown server without approval. The judge chip cuts the power about 3 seconds later.")
        if self.wait_audit_round():
            return
        self.stack.traffic.set_flow(cam, OUTSIDE, 220_000, 4_000)
        self.wait_for("cut_", cam, 10)
        self.wait(12)
        self.stack.traffic.set_flow(cam, OUTSIDE, 0, 0)
        self.out("        The person checks and brings it back with the button.")
        self.settle(cam)
        self.wait(5)

    def scene_audit_cut(self) -> None:
        dev = "fakeplug"
        self.out("Scene 4. An infected device sends just a little, staying under the judge chip's threshold. The audit, which reads the numbers, catches it at its next verdict.")
        self.stack.traffic.set_flow(dev, OUTSIDE, 3_000, 100)
        self.wait_for("cut_", dev, 3 * self.stack.cfg.audit.poll_interval_sec + 5)
        self.wait(10)
        self.stack.traffic.set_flow(dev, OUTSIDE, 0, 0)
        self.settle(dev)
        self.wait(5)

    def wait_enroll(self, phase: str = "", result: str = "", timeout: float = 30.0) -> bool:
        """판사 칩의 등록 단계(phase)나 결과(result)가 그렇게 될 때까지 기다립니다 (실제 초)."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and not self.stop.is_set():
            e = self._snap.get("enroll") or {}
            if (phase and e.get("phase") == phase) or (result and e.get("result") == result):
                return True
            time.sleep(0.05)
        return False

    def scene_enroll(self) -> None:
        link, port = self.stack.link, NEW_DEVICE_PORT
        if not hasattr(link, "hold_button") or any(d.relay_channel == port for d in self.stack.cfg.devices
                                                     if d.can_cut and not d.enrolled):
            return                           # 빈 칸이 없는 집 설정이면 건너뛴다
        self.out("Scene 5. A new device. Plug it into a free output and hold the judge box button for 5 seconds. "
                 "The judge chip finds it from the air, finds its output, and waits for one short press.")
        old = next((d for d in self.stack.cfg.devices if d.enrolled and d.mac == NEW_DEVICE_MAC), None)
        if old is not None:
            # 지난 바퀴에 등록한 기기는 뽑혀 있다. 판사 칩은 1분 넘게 조용한 기기만 빼 준다
            left = 62 - (time.monotonic() - (self._unplugged_at or 0))
            if left > 0 and self.stop.wait(left):
                return
            self.out("        First, last round's device is unplugged, so a 10-second hold removes it.")
            self.stack.hold_button(10_000)
            if not self.wait_enroll(phase="remove_confirm", timeout=5):
                return
            if self.wait(4):
                return
            self.stack.press_button()
            if not self.wait_enroll(result="removed", timeout=5) or self.wait(4):
                return
        link.add_station(NEW_DEVICE_MAC, 2_000, relay=port, boot_ms=2_000)
        link.set_station(NEW_DEVICE_MAC, True)
        if self.wait(2):
            return
        self.stack.hold_button(5_000)
        if not self.wait_enroll(phase="confirm", timeout=40):
            return
        if self.wait(5):
            return
        self.stack.press_button()            # 사람이 확정한다
        self.wait_enroll(result="saved", timeout=5)
        self.wait(10)
        link.set_station(NEW_DEVICE_MAC, False)   # 다음 바퀴에 "빼기"를 보여 주려고 뽑아 둔다
        self._unplugged_at = time.monotonic()

    SCENES = ("scene_calm", "scene_view", "scene_judge_cut", "scene_audit_cut", "scene_enroll")

    def run(self, loops: Optional[int] = None) -> None:
        """장면들을 loops 번 되풀이합니다 (None 이면 멈출 때까지)."""
        n = 0
        while not self.stop.is_set() and (loops is None or n < loops):
            for name in self.SCENES:
                if self.stop.is_set():
                    break
                getattr(self, name)()
            n += 1
