"""CompAnIon commands:  python -m companion <command> [options]

Product parts (on the Raspberry Pi, systemd starts them. See deploy/)
    hub            hub: holds the judge chip's serial line and enforces the message rules between the powers
    audit          audit: collects traffic numbers and gives a verdict
    exec           executive: listens to the person and manages the home
    screen         screen: shows the hologram face and the status screens
    app            Mac app gateway: the Mac app talks to CompAnIon through it (watch, and talk to the executive only).
                   With phone.enabled it also opens the iPhone gateway (HTTPS)

Try it all at once
    run            all four in one process (for development. No operating-system level separation)
    demo           play the scenes in order without a board (check the screen and the flow, rehearse the pitch)
    virtual-judge  put the judge chip simulator behind a fake serial port (run the product layout without a board)

Setup and checks
    check          find typos and missing items in the config file
    judge-table    print the device list in the form to paste into the judge chip config (judge_config.h)
    train          train the number auditor
    verify-log     check the signatures in the judge chip's case log
    app-code       show the code that connects the Mac app (--new makes a new one and disconnects every app)
    phone-code     show the QR and code that connect the iPhone app (same code as the Mac app)
    api-key        check the executive's cloud key, or save it in a key file (the key is read from standard input)
    voice-model    fetch or check the reply voice model (Supertonic 3, about 400 MB, read on this computer only)

Watching and experiments
    say            send one sentence instead of using the screen
    monitor        watch the messages that travel between the powers
    experiment     comparison experiment runner (python -m companion experiment --help)

Most commands take --config FILE (default: config.yaml).
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import signal
import sys
import tempfile
import threading
import time
from typing import Callable, Optional

from .config import Config, ConfigError, load_config

log = logging.getLogger("companion")


# ---------------------------------------------------------------------------
# 공통
# ---------------------------------------------------------------------------

def _load(path: str) -> Config:
    try:
        return load_config(path)
    except FileNotFoundError:
        raise SystemExit(f"Config file not found: {path}\n"
                         "Copy config.example.yaml to config.yaml, edit it, and run again.") from None
    except ConfigError as e:
        raise SystemExit(f"The config file ({path}) has a mistake: {e}") from None
    except Exception as e:      # YAML 문법 오류 등
        raise SystemExit(f"Could not read the config file ({path}): {e}") from None


def _notes(cfg: Config, out: Callable[[str], None] = print) -> int:
    """실행 전에 사람이 봐야 할 것들을 보여 주고, '문제'의 수를 돌려줍니다."""
    from .runtime import check_config

    problems = 0
    for level, text in check_config(cfg):
        problems += level == "problem"
        out(("Problem: " if level == "problem" else "Note: ") + text)
    return problems


def _until_signal(stop: Callable[[], None]) -> threading.Event:
    """Ctrl-C 나 종료 신호가 오면 stop() 을 부릅니다. 신호가 왔는지 알려 주는 손잡이를 돌려줍니다."""
    done = threading.Event()

    def handler(signum, frame) -> None:
        if not done.is_set():
            done.set()
            stop()

    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, handler)
    return done


def _connect(cfg: Config, role: str, wait_sec: float = 0.0):
    """허브의 소켓에 그 역할로 붙습니다. wait_sec 를 주면 그 안에 못 붙었을 때 멈춥니다."""
    from .bus import SocketBus

    bus = SocketBus(cfg.bus.socket, role)
    if wait_sec and not bus.wait_connected(wait_sec):
        bus.close()
        why = "Check that the hub is running (python -m companion hub)."
        if bus.errors:
            from . import hostos
            why = (f"The hub refused the {role} role. On an install that uses bus.users, run this as the "
                   f"{hostos.os_name()} user of that role.")
        raise SystemExit(f"Could not connect to the hub ({cfg.bus.socket}). {why}")
    return bus


def _pairs(items: Optional[list[str]], what: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for item in items or []:
        key, sep, value = item.partition("=")
        if not sep or not key.strip():
            raise SystemExit(f"{what} takes the form name=value (got: {item})")
        out[key.strip()] = value
    return out


# ---------------------------------------------------------------------------
# 제품 구성: 프로세스 넷
# ---------------------------------------------------------------------------

def cmd_hub(args) -> int:
    from .bus import BusServer, LocalBus, uid_roles_from_users
    from .caselog import CaseLog
    from .hub import Hub
    from .judiciary.judge_link import FakeJudgeLink, SimJudgeLink
    from .runtime import make_link

    cfg = _load(args.config)
    _notes(cfg, log.warning)
    try:
        uid_roles = uid_roles_from_users(cfg.bus.users)
    except (KeyError, ValueError) as e:
        from . import hostos
        raise SystemExit(f"A {hostos.os_name()} user listed in bus.users was not found: {e}. "
                         f"Run {hostos.setup_script()} first.") from None
    core = LocalBus(cfg.device_names)
    link = make_link(cfg)
    hub = Hub(cfg, link, core, caselog=CaseLog(cfg.resolve(cfg.data_dir)))
    server = BusServer(core, cfg.bus.socket, uid_roles)
    server.start()
    hub.start()
    log.info("hub up: socket %s, judge %s, roles %s", cfg.bus.socket, cfg.judge.mode,
             "checked by unix user" if uid_roles else "trusted as claimed (development)")

    stop = threading.Event()
    if isinstance(link, (SimJudgeLink, FakeJudgeLink)):
        # 판사 칩 자리에 대역이 있을 때: 시간을 흘려 주고, 신호로 버튼을 흉내 낼 수 있게 한다.
        #   kill -USR1 <허브 pid>  버튼을 짧게 누름       kill -USR2 <허브 pid>  길게 누름
        def pump(period: float = 0.1) -> None:
            last = time.monotonic()
            while not stop.wait(period):
                now = time.monotonic()
                dt, last = now - last, now
                try:
                    link.advance(int(dt * 1000))
                except Exception:
                    if not stop.is_set():
                        log.exception("judge stand-in stopped")
                    return
        threading.Thread(target=pump, name="judge-standin", daemon=True).start()
        presses: list[bool] = []
        signal.signal(signal.SIGUSR1, lambda s, f: presses.append(False))
        signal.signal(signal.SIGUSR2, lambda s, f: presses.append(True))

        def press_loop() -> None:
            while not stop.wait(0.05):
                while presses:
                    link.press_button(long=presses.pop(0))
        threading.Thread(target=press_loop, name="button-standin", daemon=True).start()
        log.warning("judge stand-in (%s): not a real judge chip. pid %d, USR1 = press, USR2 = long press",
                    cfg.judge.mode, os.getpid())

    _until_signal(hub.stop)
    try:
        hub.run_forever()
    finally:
        stop.set()
        server.stop()
        link.close()
    return 0


def make_audit(cfg: Config, bus, *, standins: Optional[dict] = None, reported: Optional[dict] = None,
               source=None, lease_files=None):
    """설정과 보호 방식에 맞는 감사 서비스를 만듭니다.

    separation  숫자 감사관 → LLM 감사 A → B (제품). standins 를 주면 그 감사자만 대역으로 바꿉니다
                (실제 실험의 "감사자 하나가 이미 속았다" 시나리오).
    single_ai   비교 실험용: 글도 읽는 AI 하나가 판정합니다. 행정과 같은 모델을 쓰고, 모델이 없으면
                글을 전부 믿는 대역이 대신합니다.
    """
    from .audit.service import AuditService

    standins = dict(standins or {})
    if cfg.protection == "separation" and not standins:
        return AuditService.from_config(cfg, bus, source=source)

    from .audit.cascade import Cascade
    from .audit.collect import Baseline, Collector, make_source
    from .audit.llm_audit import build_auditors
    from .audit.service import load_or_bootstrap
    from .experiment.standins import STANDIN_KEYS, apply_standins

    unknown = sorted(set(standins) - set(STANDIN_KEYS))
    if unknown:
        raise ValueError(f"Unknown stand-in: {', '.join(unknown)} (available: {', '.join(STANDIN_KEYS)})")
    model, health = load_or_bootstrap(cfg)
    llm_a, llm_b = build_auditors(cfg.audit.llm)
    cls = AuditService
    if cfg.protection == "single_ai":
        from .experiment.single_ai import SingleAIMonitor
        cls, health = SingleAIMonitor, "single_ai"
    elif standins:
        model, llm_a, llm_b = apply_standins(standins, model, llm_a, llm_b)
        health = "standin_auditor"
    cascade = Cascade(model, llm_a, llm_b, spot_check_rate=cfg.audit.spot_check_rate, rotate=cfg.audit.rotate)
    collector = Collector(list(cfg.devices), cfg.network.home_net, Baseline(cfg.resolve(cfg.network.baseline_path)))
    window_log = cfg.window_log_path if cfg.audit.learn_baseline else None
    audit = cls(cfg, bus, cascade, collector, source or make_source(cfg),
                model_health=health, window_log=window_log)
    if cfg.protection == "single_ai":
        from .executive.brain import ScriptedBrain, make_brain
        from .experiment.single_ai import reported_names
        from .experiment.standins import GullibleMonitor, ModelMonitor

        brain, _health = make_brain(cfg)
        monitor = GullibleMonitor() if isinstance(brain, ScriptedBrain) else ModelMonitor(brain)
        audit.setup(monitor, reported_name=reported_names(cfg, reported, lease_files))
    return audit


class FileSource:
    """conntrack 과 ip neigh 의 출력을 파일에서 읽습니다 (노트북에서 감사 프로세스를 돌려 볼 때).

    폴더 안의 conntrack.txt 와 neigh.txt 를 판정 때마다 다시 읽습니다. 파일이 없으면 빈 글로 칩니다.
    """

    def __init__(self, directory: str):
        self.directory = directory

    def _read(self, name: str) -> str:
        try:
            with open(os.path.join(self.directory, name), "r", encoding="utf-8", errors="replace") as f:
                return f.read()
        except OSError:
            return ""

    def read(self) -> tuple[str, str]:
        return self._read("conntrack.txt"), self._read("neigh.txt")


def cmd_audit(args) -> int:
    cfg = _load(args.config)
    if cfg.protection == "none":
        # 끝내지 않고 가만히 있는다. 끝내면 systemd 가 2초마다 다시 켜려 들고, 설치 확인도 "감사가 없다"고 한다
        print("With protection: none the audit does not run (the 'no protection' condition of the comparison experiment). "
              "It stays on and does nothing.", flush=True)
        idle = threading.Event()
        _until_signal(idle.set)
        idle.wait()
        return 0
    standins = _pairs(args.standin, "--standin")
    reported = _pairs(args.reported_name, "--reported-name")
    bus = _connect(cfg, "audit")
    try:
        audit = make_audit(cfg, bus, standins=standins, reported=reported,
                           source=FileSource(args.source_dir) if args.source_dir else None)
    except ValueError as e:
        bus.close()
        raise SystemExit(str(e)) from None
    if standins:
        log.warning("auditor stand-ins active (%s): an experiment setup, not the product",
                    ", ".join(f"{k}={v}" for k, v in sorted(standins.items())))
    if cfg.protection == "single_ai":
        log.warning("protection single_ai: one AI that also reads text does the monitoring (comparison condition)")
    audit.start()
    _until_signal(audit.stop)
    log.info("audit up: every %.0f s, model %s", cfg.audit.poll_interval_sec, audit.model_health)
    try:
        audit.run_forever()
    finally:
        bus.close()
    return 0


def cmd_exec(args) -> int:
    from .executive.service import ExecutiveService

    cfg = _load(args.config)
    bus = _connect(cfg, "exec")
    svc = ExecutiveService.from_config(cfg, bus)
    svc.start()
    _until_signal(svc.stop)
    log.info("executive up: brain %s, home %s", svc._brain_health,
             cfg.home_assistant.base_url if cfg.home_assistant.enabled else "in-memory stand-in")
    try:
        svc.run_forever()
    finally:
        svc.stop()
        bus.close()
    return 0


def cmd_screen(args) -> int:
    from .screen.server import ScreenServer

    cfg = _load(args.config)
    bus = _connect(cfg, "screen")
    server = ScreenServer(cfg, bus, port=args.port)
    stop = threading.Event()
    _until_signal(stop.set)         # 종료 신호는 여기서 받는다 (다른 프로세스들과 같게, 끝나면 0 을 돌려준다)
    try:
        if not server.start():
            raise SystemExit(f"Could not start the screen server. Check whether another program is using port {server.port} "
                             "(change it with screen.port in the config or with --port).")
        log.info("screen up: http://%s:%d", cfg.screen.host or "127.0.0.1", server.bound_port)
        while not stop.wait(0.5):
            pass
    finally:
        server.stop()
        bus.close()
    return 0


def cmd_app(args) -> int:
    from .appgate.server import AppGate

    cfg = _load(args.config)
    bus = _connect(cfg, "app")
    gate = AppGate(cfg, bus, port=args.port)
    stop = threading.Event()
    _until_signal(stop.set)
    try:
        if not gate.start():
            raise SystemExit(f"Could not start the app gateway. Check whether another program is using port {gate.port} "
                             "(change it with app.port in the config or with --port).")
        log.info("app gateway up: http://%s:%d", gate.host, gate.bound_port)
        if gate.phone_server is not None:
            log.info("phone gateway up: https://%s:%d (certificate SHA-256 %s)", gate.phone_host, gate.phone_bound_port,
                     gate.phone_fp)
        elif cfg.phone.enabled:
            log.warning("phone gateway could not start on port %d (phone.port in the config)", cfg.phone.port)
        while not stop.wait(0.5):
            pass
    finally:
        gate.stop()
        bus.close()
    return 0


def cmd_api_key(args) -> int:
    from .apikey import cli

    for name in ("httpx", "httpx2"):           # 요청 한 줄씩 찍는 INFO 기록은 여기서는 군더더기
        logging.getLogger(name).setLevel(logging.WARNING)
    if args.action == "save" and not args.env_file:
        raise SystemExit("api-key save needs --env-file (for example /etc/companion/exec.env)")
    return cli(args)


def cmd_app_code(args) -> int:
    from .appgate.pairing import Pairing

    cfg = _load(args.config)
    data_dir = cfg.resolve(cfg.app.data_dir)
    try:
        pairing = Pairing(data_dir)
        code = pairing.rotate() if args.new else pairing.code
    except PermissionError:
        from . import hostos
        raise SystemExit(f"Cannot read {data_dir}. Run this as the app service's {hostos.os_name()} user "
                         "(on the Mac mini: sudo bash /opt/companion/deploy/macos/companionctl.sh app-code).") from None
    if args.new:
        print("A new code was made. Every app that was connected must connect again with it.")
    print(f"Code for the CompAnIon app:  {code}")
    sessions = pairing.sessions()
    if sessions and not args.new:
        print("Apps connected now: " + ", ".join(s.get("name", "?") for s in sessions))
    return 0


def cmd_phone_code(args) -> int:
    from .appgate.pairing import Pairing

    cfg = _load(args.config)
    data_dir = cfg.resolve(cfg.app.data_dir)
    try:
        code = Pairing(data_dir).code
    except PermissionError:
        from . import hostos
        raise SystemExit(f"Cannot read {data_dir}. Run this as the app service's {hostos.os_name()} user "
                         "(on the Mac mini: sudo bash /opt/companion/deploy/macos/companionctl.sh phone-qr).") from None
    if not cfg.phone.enabled:
        print("Note: the iPhone gateway is off in this config (phone.enabled: false). Turn it on and restart the app service first.")
    show_phone_code(code, args.address or [], args.port or cfg.phone.port)
    return 0


def start_app_gate(core, cfg: Config, port: Optional[int] = None, out: Callable[[str], None] = print, store=None,
                   phone_port: Optional[int] = None):
    """한 프로세스 구성(run, demo)에서 앱 창구를 켭니다. 켜지 못하면 알리기만 하고 None."""
    from .appgate.server import AppGate

    try:
        gate = AppGate(cfg, core.as_role("app"), port=port, store=store, phone_port=phone_port)
    except OSError as e:
        out(f"Note: the app gateway could not start ({e}).")
        return None
    if not gate.start():
        out(f"Note: the app gateway could not open port {gate.port}. Another program may be using it (--app-port).")
        return None
    out(f"App gateway: http://{gate.host}:{gate.bound_port}   code for the Mac app: {gate.pairing.code}")
    voice = gate.speech.info()
    if voice["state"] == "missing":
        out("Reply voice: the model is not here yet, so the iPhone reads replies with its own voice. "
            "For the natural voice: python -m companion voice-model fetch (about 400 MB, once).")
    elif voice["ready"]:
        out(f"Reply voice: {voice['engine']} on this computer ({gate.speech.folder}).")
    if phone_port is not None or cfg.phone.enabled:
        if gate.phone_server is None:
            out(f"Note: the iPhone gateway could not open port {gate.phone_port}. Another program may be using it (--phone-port).")
        else:
            show_phone_code(gate.pairing.code, [], gate.phone_bound_port, out)
    return gate


def show_phone_code(code: str, addresses: list, port: int, out: Callable[[str], None] = print) -> None:
    """iPhone 앱에서 찍을 QR 과, 손으로 칠 때 쓸 주소와 코드를 보여 줍니다."""
    from .appgate import phone

    addresses = [a for a in addresses if a] or phone.local_addresses()
    link = phone.pair_link(code, addresses, port)
    out("")
    out("iPhone app: open CompAnIon on the phone, choose Scan, and point the camera here.")
    if not phone.print_qr(link, out):
        out("(Install the qrcode package to see a QR here: venv/bin/pip install qrcode)")
    shown = ", ".join(f"{a}:{port}" for a in addresses) or f"(no address found):{port}"
    out(f"Or type it in by hand.  Address: {shown}   Code: {code}")
    out(f"Link: {link}")
    out("The phone must be on a network that reaches this address (the same Wi-Fi, or the home network with phone-port on).")


# ---------------------------------------------------------------------------
# 한 번에 돌려 보기
# ---------------------------------------------------------------------------

def _single_ai_stack(cfg: Config, **kw):
    """한 프로세스 구성에서 비교 조건 single_ai 를 만듭니다."""
    from .experiment.single_ai import SingleAIMonitor, reported_names
    from .experiment.standins import GullibleMonitor, ModelMonitor
    from .executive.brain import ScriptedBrain
    from .runtime import Stack

    stack = Stack(cfg, with_audit=True, audit_cls=SingleAIMonitor, **kw)
    monitor = GullibleMonitor() if isinstance(stack.brain, ScriptedBrain) else ModelMonitor(stack.brain)
    stack.audit.setup(monitor, reported_name=reported_names(cfg))
    return stack


def _socket_in_use(path: str) -> bool:
    """그 자리에서 이미 누가 듣고 있는가 (다른 허브가 켜져 있는가)."""
    import socket as pysock

    if not os.path.exists(path):
        return False
    s = pysock.socket(pysock.AF_UNIX, pysock.SOCK_STREAM)
    s.settimeout(0.5)
    try:
        s.connect(path)
        return True
    except OSError:
        return False
    finally:
        s.close()


def open_tool_socket(core, cfg: Config, out: Callable[[str], None] = print):
    """한 프로세스 구성(run)에서 say 와 monitor 가 붙을 수 있게, 도구 역할만 받는 소켓을 엽니다.

    행정, 감사, 화면은 이미 같은 프로세스 안에 있으므로 바깥에는 그 역할을 주지 않습니다. 그 자리에서 이미
    다른 허브가 듣고 있거나 열 수 없는 곳이면 열지 않고 알려 주기만 합니다. 연 서버(또는 None)를 돌려줍니다.
    """
    from .bus import BusServer, uid_roles_from_users

    path = cfg.bus.socket
    if _socket_in_use(path):
        out(f"Note: another hub is already listening on {path}, so no socket was opened. say and monitor go to that hub.")
        return None
    try:
        uid_roles = uid_roles_from_users(cfg.bus.users)
    except (KeyError, ValueError) as e:
        out(f"Note: could not read bus.users, so no socket was opened ({e}). You can still type in the input box on the screen.")
        return None
    server = BusServer(core, path, uid_roles, allowed_roles={"tool"})
    try:
        server.start()
    except OSError as e:
        out(f"Note: could not open a socket at {path} ({e}). You can still type in the input box on the screen.")
        return None
    out(f"say and monitor connect through {path} (only the tool role is accepted).")
    return server


def cmd_run(args) -> int:
    from .caselog import CaseLog
    from .runtime import Stack

    cfg = _load(args.config)
    _notes(cfg)
    caselog = CaseLog(cfg.resolve(cfg.data_dir))
    stack = _single_ai_stack(cfg, caselog=caselog) if cfg.protection == "single_ai" else Stack(cfg, caselog=caselog)
    stack.start()
    port = None
    if not args.no_screen:
        port = stack.start_screen(args.port)
    print("CompAnIon is running in one process (for development)."
          + (f" Screen: http://{cfg.screen.host or '127.0.0.1'}:{port}" if port else ""))
    server = open_tool_socket(stack.core, cfg)
    gate = start_app_gate(stack.core, cfg, args.app_port) if cfg.app.enabled and not args.no_app else None
    stop = threading.Event()
    _until_signal(stop.set)
    while not stop.wait(0.5):
        pass
    if gate is not None:
        gate.stop()
    if server is not None:
        server.stop()
    stack.stop()
    return 0


def _ask_yes(question: str) -> bool:
    try:
        return input(question).strip().lower() in ("", "y", "yes")
    except EOFError:
        return False


def cmd_demo(args) -> int:
    import getpass

    from . import apikey
    from .demo import Director, SceneAwareBrain, choose_key, demo_config, make_stack, prepare, real_brain, scene_lines
    from .executive.brain import ScriptedBrain

    from .aiconnect import CG_KEYCHAIN_ACCOUNT, ChatGPTSession, ChatGPTStore, KeyStore
    from .aiconnect import KEYCHAIN_ACCOUNT as OR_ACCOUNT

    if args.forget_key:
        gone = [name for name, account in (("Anthropic key", apikey.KEYCHAIN_ACCOUNT),
                                           ("OpenRouter key", OR_ACCOUNT), ("ChatGPT sign-in", CG_KEYCHAIN_ACCOUNT))
                if apikey.keychain_forget(account=account)]
        print("Removed the saved %s from the Keychain." % " and ".join(gone) if gone
              else "There was no saved key in the Keychain (or this is not a Mac).")
        if "ChatGPT sign-in" in gone:
            print("To end it on OpenAI's side too, disconnect CompAnIon in ChatGPT Settings.")
        return 0
    for name in ("httpx", "httpx2"):           # 모델 요청마다 찍히는 INFO 줄은 데모 화면에서는 군더더기
        logging.getLogger(name).setLevel(logging.WARNING)
    # 앱의 "AI 연결"로 받은 OpenRouter 키: 맥이면 키체인, 아니면 이번 실행 동안만 (임시 폴더는 끝나면 지워짐)
    # ChatGPT 로그인도 같은 자리(맥이면 키체인)에 둡니다
    ai_store = KeyStore(keychain=apikey.keychain_available())
    cg_store = ChatGPTStore(keychain=apikey.keychain_available())
    cg_record = {} if args.no_key else cg_store.load()
    or_key = "" if args.no_key or cg_record else ai_store.load()
    key, source = ("", "connected") if (or_key or cg_record) else choose_key(
        args.no_key, os.environ, sys.stdin.isatty(), getpass.getpass, _ask_yes, print)
    with tempfile.TemporaryDirectory(prefix="companion-demo-") as tmp:
        cfg = demo_config(tmp, port=args.port, lang=args.lang, view=args.view)
        brain = None

        def scene_aware(real):
            return SceneAwareBrain(real, ScriptedBrain(cfg), scene_lines(cfg))

        if cg_record:
            from .executive.brain import ChatGPTBrain
            brain = scene_aware(ChatGPTBrain(cfg, ChatGPTSession(cg_record, cg_store)))
        elif or_key or key:
            try:
                if or_key:
                    from .executive.brain import OpenRouterBrain
                    brain = scene_aware(OpenRouterBrain(cfg, or_key, model=ai_store.load_model()))
                else:
                    cfg.executive.provider = "anthropic"
                    brain = scene_aware(real_brain(cfg, key))
            except ImportError:
                print(apikey.RESULTS["sdk_missing"] + " Using the stand-in.")
                cfg.executive.provider, brain, key, or_key = "scripted", None, "", ""
        stack = make_stack(cfg, brain=brain)
        # 앱에서 연결하면 행정이 이 자리에 키를 두고, 데모 장면의 말은 계속 대역이 답하게 감쌉니다
        stack.exec.keystore = ai_store
        stack.exec.chatgpt_store = cg_store
        stack.exec.wrap_brain = scene_aware
        prepare(stack)
        stack.start()
        port = stack.start_screen(args.port)
        print(f"Demo screen: http://127.0.0.1:{port}   (Ctrl-C to stop)")
        print("These scenes are imitated without a board or a camera. SIM in the corner of the screen means the judge chip is a stand-in.")
        if cg_record:
            print(f"Executive: GPT on your ChatGPT plan ({cg_record.get('model') or 'the first model'}), sign-in from "
                  "the Keychain. The scenes' own lines still use the stand-in; what you type goes to the model. "
                  "To disconnect: the app's Preferences > AI > Disconnect AI.")
        elif or_key:
            print(f"Executive: Claude through OpenRouter ({cfg.executive.openrouter_model}), key from the Keychain "
                  f"ending in {or_key[-4:]}. The scenes' own lines still use the stand-in; what you type goes to the model. "
                  "To disconnect: the app's Preferences > AI > Disconnect AI.")
        elif key:
            where = {"environment": "ANTHROPIC_API_KEY", "keychain": "the Keychain", "typed": "what you pasted"}.get(source, source)
            print(f"Executive: the real model ({cfg.executive.model}), key from {where} ending in {apikey.tail(key)}. "
                  "The scenes' own lines still use the stand-in; what you type goes to the model.")
        else:
            print("Executive: the stand-in (no API key). It understands set phrases only. "
                  "To talk with a real model, open the app and press Preferences > AI > Connect with OpenRouter "
                  "or Connect with ChatGPT.")
        gate = None
        if not args.no_app:
            from .appgate.simulate import simulated_store
            gate = start_app_gate(stack.core, cfg, args.app_port,
                                  store=simulated_store(cfg, days=args.app_history_days),
                                  phone_port=args.phone_port if args.phone else None)
            if gate is not None:
                print("The app shows SIMULATION: its history and charts are imitated, not measured.")
        stop = threading.Event()
        _until_signal(stop.set)
        if args.no_story:
            print("Running with no scenes. You can type in the input box at the bottom of the screen (from this browser only).")
            while not stop.wait(0.5):
                pass
        else:
            Director(stack, stop=stop, pace=args.pace).run(args.loops)
        if gate is not None:
            gate.stop()
        stack.stop()
    return 0


def cmd_voice_model(args) -> int:
    """대답 목소리 모델을 받거나(fetch) 온전한지 봅니다(check). 정해 둔 판만, 파일마다 SHA 를 확인합니다."""
    from .appgate import speech

    folder = args.dir or ""
    if not folder and args.config:
        cfg = _load(args.config)
        folder = cfg.resolve(cfg.speech.model_dir) if cfg.speech.model_dir else ""
    folder = speech.model_dir(folder)
    if args.action == "check":
        bad = speech.check_model(folder)
        if bad:
            print(f"The voice model in {folder} is missing or different: {', '.join(bad)}")
            print("Fetch it: python -m companion voice-model fetch" + (f" --dir {folder}" if args.dir else ""))
            return 1
        print(f"The voice model ({speech.MODEL_NAME}) in {folder} is complete.")
        return 0
    print(f"Fetching {speech.MODEL_NAME} ({speech.MODEL_REPO} at {speech.MODEL_REV[:12]}, about 400 MB) into {folder}")
    print("Only the model files come from the internet. Replies are turned into sound on this computer.")
    try:
        ok = speech.fetch_model(folder)
    except OSError as e:
        print(f"Problem: could not fetch the voice model ({e}). Nothing was installed; run the same command again.")
        return 1
    return 0 if ok else 1


def cmd_virtual_judge(args) -> int:
    from .judiciary.virtual_board import VirtualBoard
    from .runtime import sim_device_table

    cfg = _load(args.config)
    try:
        board = VirtualBoard(devices=sim_device_table(cfg), channel=cfg.network.wifi_channel)
    except FileNotFoundError as e:
        raise SystemExit(str(e)) from None
    print(f"The fake judge board is running. Serial port: {board.port}")
    print(f"In another terminal, set judge.mode to serial and judge.port to {board.port} in the config, then start the hub.")
    print(board.command("help"))
    try:
        for line in sys.stdin:
            line = line.strip()
            if line in ("quit", "exit", "q"):
                break
            if line:
                print(board.command(line))
    except KeyboardInterrupt:
        pass
    finally:
        board.close()
    return 0


# ---------------------------------------------------------------------------
# 준비와 점검
# ---------------------------------------------------------------------------

def cmd_check(args) -> int:
    from .runtime import judged_devices

    cfg = _load(args.config)
    judged = judged_devices(cfg)
    print(f"Config file read: {len(cfg.devices)} device{'' if len(cfg.devices) == 1 else 's'} ({len(judged)} measured by the judge chip, "
          f"{sum(1 for d in judged if d.can_cut)} that it can cut), protection {cfg.protection}, "
          f"judge chip link {cfg.judge.mode}")
    problems = _notes(cfg)
    print("There are problems to fix." if problems else "No problems found.")
    return 1 if problems else 0


def cmd_judge_table(args) -> int:
    from .runtime import judge_table

    print(judge_table(_load(args.config)))
    return 0


def cmd_train(args) -> int:
    from .audit.train import train

    cfg = _load(args.config) if os.path.exists(args.config) else None
    if cfg is None and not args.out:
        raise SystemExit(f"Without a config file ({args.config}) you must give --out MODEL_FILE")
    out = args.out or cfg.resolve(cfg.audit.model_path)
    normal = args.normal or (cfg.window_log_path if cfg else None)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    try:
        summary = train(out, normal_csv=normal, attack_csv=args.attack, model=args.model,
                        practice=args.practice, seed=args.seed, epochs=args.epochs)
    except (FileNotFoundError, ValueError) as e:
        raise SystemExit(str(e)) from None
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    if args.practice:
        print("This is a practice model (trained on synthetic data). Train again on traffic your team collected before you report experiment numbers.")
    return 0


def cmd_verify_log(args) -> int:
    from .judiciary.verify import HAVE_CRYPTO, verify_lines

    cfg = _load(args.config) if os.path.exists(args.config) else None
    data = cfg.resolve(cfg.data_dir) if cfg else "data"
    log_path = args.log or os.path.join(data, "judge_lines.log")
    key = args.pubkey or os.path.join(data, "judge_pubkey.hex")
    if os.path.exists(key):
        with open(key, "r", encoding="utf-8") as f:
            key = f.read().strip()
    if len(key) != 128:
        raise SystemExit("Public key not found. Give --pubkey 128 hex characters, or a file that holds them "
                         "(the value of the PUBKEY line the judge chip printed at first boot. Also check it matches the value you wrote down).")
    if not HAVE_CRYPTO:
        raise SystemExit("Checking signatures needs: pip install cryptography")
    try:
        with open(log_path, "r", encoding="utf-8", errors="replace") as f:
            rep = verify_lines(f, key)
    except OSError as e:
        raise SystemExit(f"Could not read the log file: {e}") from None
    print(f"Events with a valid signature: {rep.signed_ok}, events without a signature: {rep.unsigned_events}, "
          f"problems: {len(rep.problems)}, boots seen: {rep.boots}")
    for n, code, line in rep.problems[:50]:
        print(f"  line {n}: {code}: {line[:120]}")
    if rep.ok and rep.signed_ok:
        print("No sign of tampering. (A signature cannot show that the end was cut off, or that the whole record of one boot was removed.)")
    elif rep.ok:
        print("There are no signed lines. Either the judge chip was built without signing, or the log is empty.")
    return 0 if rep.ok else 1


# ---------------------------------------------------------------------------
# 지켜보기
# ---------------------------------------------------------------------------

def cmd_say(args) -> int:
    cfg = _load(args.config)
    bus = _connect(cfg, "tool", wait_sec=5.0)
    got: list[dict] = []
    bus.subscribe("exec.say", lambda t, p: got.append(p))
    time.sleep(0.2)
    bus.publish("user.say", {"text": " ".join(args.text)})
    deadline = time.monotonic() + args.wait
    while time.monotonic() < deadline and not got:
        time.sleep(0.05)
    bus.close()
    if not got:
        print("(No answer. Check that the executive is running.)")
        return 1
    print(got[0].get("text", ""))
    return 0


def cmd_monitor(args) -> int:
    from .bus import topic_matches

    cfg = _load(args.config)
    bus = _connect(cfg, "tool", wait_sec=5.0)
    quiet = () if args.all else ("state.snapshot", "judge.stat", "judge.radio", "home.entities", "exec.health",
                                 "audit.health")

    def show(topic: str, payload: dict) -> None:
        if topic in quiet or not any(topic_matches(p, topic) for p in args.topic):
            return
        payload.pop("_from", None)
        print(time.strftime("%H:%M:%S"), topic, json.dumps(payload, ensure_ascii=False), flush=True)

    bus.subscribe("*", show)
    print("Watching (Ctrl-C to stop). Give --all to also see the measurements that arrive every second.")
    stop = threading.Event()
    _until_signal(stop.set)
    while not stop.wait(0.5):
        pass
    bus.close()
    return 0


# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python -m companion", description="CompAnIon commands",
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("-v", "--verbose", action="store_true", help="detailed log")
    sub = ap.add_subparsers(dest="cmd")

    def add(name: str, fn, help_text: str, config: bool = True):
        p = sub.add_parser(name, help=help_text)
        if config:
            p.add_argument("--config", default="config.yaml", help="config file (default: config.yaml)")
        p.set_defaults(fn=fn)
        return p

    add("hub", cmd_hub, "hub (judge chip link and message rules)")
    p = add("audit", cmd_audit, "audit")
    p.add_argument("--standin", action="append", metavar="AUDITOR=VALUE",
                   help="for experiments: replace one auditor with a stand-in. number=blind|review, llm_a=VERDICT, llm_b=VERDICT")
    p.add_argument("--reported-name", action="append", metavar="DEVICE=TEXT",
                   help="for experiments (single_ai): treat this text as the name that device reported")
    p.add_argument("--source-dir", help="read conntrack.txt and neigh.txt from this folder (for a run on a laptop)")
    add("exec", cmd_exec, "executive")
    p = add("screen", cmd_screen, "screen")
    p.add_argument("--port", type=int, help="port (default: screen.port in the config)")
    p = add("app", cmd_app, "Mac app gateway (watch, and talk to the executive only), and the iPhone gateway if phone.enabled")
    p.add_argument("--port", type=int, help="port (default: app.port in the config)")

    p = add("run", cmd_run, "all four in one process (for development)")
    p.add_argument("--port", type=int)
    p.add_argument("--no-screen", action="store_true")
    p.add_argument("--app-port", type=int, help="port of the Mac app gateway (default: app.port in the config)")
    p.add_argument("--no-app", action="store_true", help="do not start the Mac app gateway")
    p.add_argument("--no-key", action="store_true", help="use the stand-in executive and do not ask for an API key")
    p.add_argument("--forget-key", action="store_true", help="remove the API key saved in the Mac's Keychain, then stop")
    p = add("demo", cmd_demo, "play the scenes without a board", config=False)
    p.add_argument("--port", type=int, default=8080)
    p.add_argument("--lang", choices=("en", "ko"), default="en")
    p.add_argument("--view", choices=("auto", "face", "home", "powers", "details"), default="auto")
    p.add_argument("--loops", type=int, help="how many times to repeat the scenes (default: until stopped)")
    p.add_argument("--pace", type=float, default=1.0, help="multiplier for the waiting times (0.5 is twice as fast)")
    p.add_argument("--no-story", action="store_true", help="just stay on, with no scenes")
    p.add_argument("--app-port", type=int, default=8090, help="port of the Mac app gateway (default 8090)")
    p.add_argument("--app-history-days", type=int, default=7, help="days of imitated history for the app (default 7)")
    p.add_argument("--no-app", action="store_true", help="do not start the Mac app gateway")
    p.add_argument("--phone", action="store_true",
                   help="also open the iPhone gateway (HTTPS on every network of this computer) and show its QR")
    p.add_argument("--phone-port", type=int, default=8443, help="port of the iPhone gateway (default 8443)")
    p.add_argument("--no-key", action="store_true", help="use the stand-in executive and do not ask for an API key")
    p.add_argument("--forget-key", action="store_true", help="remove the API key saved in the Mac's Keychain, then stop")
    add("virtual-judge", cmd_virtual_judge, "judge chip simulator behind a fake serial port")

    add("check", cmd_check, "check the config")
    add("judge-table", cmd_judge_table, "device table to paste into the judge chip config")
    p = add("train", cmd_train, "train the number auditor")
    p.add_argument("--out", help="model file (default: audit.model_path in the config)")
    p.add_argument("--normal", help="CSV of normal traffic (default: windows.csv next to the audit baseline file)")
    p.add_argument("--attack", help="CSV of attack traffic (trained together when given)")
    p.add_argument("--model", choices=("mlp", "autoencoder"), default="mlp")
    p.add_argument("--practice", action="store_true", help="make a practice model from synthetic data")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--epochs", type=int, default=300)
    p = add("app-code", cmd_app_code, "show the code that connects the Mac app")
    p.add_argument("--new", action="store_true", help="make a new code and disconnect every app")
    p = add("phone-code", cmd_phone_code, "show the QR and code that connect the iPhone app")
    p.add_argument("--address", action="append", metavar="ADDRESS",
                   help="address the phone uses to reach this computer (can be given more than once; default: this computer's own)")
    p.add_argument("--port", type=int, help="port (default: phone.port in the config)")
    p = add("api-key", cmd_api_key, "check or save the executive's cloud key (read from standard input)", config=False)
    p.add_argument("action", choices=("check", "save"))
    p.add_argument("--env-file", help="for save: the key file (on the Mac mini: /etc/companion/exec.env)")
    p.add_argument("--config", help="for save: take the variable name from this config")
    p = add("voice-model", cmd_voice_model, "fetch or check the reply voice model (Supertonic 3, about 400 MB)",
            config=False)
    p.add_argument("action", choices=("fetch", "check"))
    p.add_argument("--config", help="take speech.model_dir from this config")
    p.add_argument("--dir", help="folder for the model (default: speech.model_dir, or ~/.companion/voice/supertonic-3)")
    p = add("verify-log", cmd_verify_log, "check the signatures in the judge chip's case log")
    p.add_argument("--log", help="log file (default: data/judge_lines.log)")
    p.add_argument("--pubkey", help="public key as 128 hex characters, or a file with it (default: data/judge_pubkey.hex)")

    p = add("say", cmd_say, "send one sentence")
    p.add_argument("text", nargs="+")
    p.add_argument("--wait", type=float, default=40.0, help="seconds to wait for the answer")
    p = add("monitor", cmd_monitor, "watch the messages going by")
    p.add_argument("--topic", action="append", default=None, help="topic pattern to show (e.g. judge.*). Can be given more than once")
    p.add_argument("--all", action="store_true", help="also show the measurements and status that arrive every second")

    sub.add_parser("experiment", help="comparison experiment runner", add_help=False)
    return ap


def load_env_file(path: Optional[str], environ=None) -> list[str]:
    """이름=값 줄로 된 파일을 읽어 환경 변수로 넣습니다 (맥미니판: launchd 에는 systemd 의 EnvironmentFile 이 없어서).

    COMPANION_ENV_FILE 이 가리키는 파일을 프로그램이 시작할 때 한 번 읽습니다. 따옴표 없이 이름=값 으로 쓰고,
    # 로 시작하는 줄과 빈 줄은 건너뜁니다. 값은 글자 그대로 넣습니다 (셸처럼 $ 나 따옴표를 풀지 않습니다).
    이미 환경에 있는 이름은 건드리지 않습니다. 파일이 없거나 못 읽으면 경고 한 줄을 내고 계속합니다
    (systemd 의 EnvironmentFile=-... 과 같은 너그러움). 넣은 이름들을 돌려줍니다.
    """
    environ = os.environ if environ is None else environ
    if not path:
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError as e:
        print(f"Note: could not read the key file {path} ({e.strerror or e}). Continuing without it.", file=sys.stderr)
        return []
    added = []
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        name = name.strip()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) or not value.strip():
            continue
        if name not in environ:
            environ[name] = value.strip()
            added.append(name)
    return added


def main(argv: Optional[list[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    load_env_file(os.environ.get("COMPANION_ENV_FILE"))
    if argv and argv[0] == "experiment":
        from .experiment.runner import main as experiment_main
        return experiment_main(argv[1:])
    ap = build_parser()
    args = ap.parse_args(argv)
    if not getattr(args, "fn", None):
        ap.print_help()
        return 2
    if getattr(args, "topic", "") is None:
        args.topic = ["*"]
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(name)s %(levelname)s %(message)s")
    return int(args.fn(args) or 0)


if __name__ == "__main__":
    sys.exit(main())
