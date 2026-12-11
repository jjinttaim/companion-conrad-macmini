"""판사 칩과 주고받는 연결.

JudgeLink 가 공통 인터페이스이고, 구현이 셋 있습니다.

- SerialJudgeLink: 진짜 ESP32-S3 판사 칩에 USB 시리얼로 연결합니다 (pyserial 필요).
- SimJudgeLink:    보드에 올라가는 C 코드(firmware/judge_core)를 PC 에서 그대로 돌리는
                   시뮬레이터(firmware/host/judge_sim)에 연결합니다. 전파는 단순한 모형입니다.
- FakeJudgeLink:   C 컴파일러가 없는 환경을 위한 순수 파이썬 흉내. 핵심 규칙만 따라 합니다.
                   (tests/test_judge_conformance.py 가 시뮬레이터와 같은 결과를 내는지 확인합니다.)

어느 쪽이든 Pi 가 할 수 있는 것은 cut(), request(), status() 뿐입니다. approve() 나 restore() 는
일부러 없습니다. 승인과 복구는 사람이 판사 박스의 버튼을 눌러야 합니다. SimJudgeLink 와
FakeJudgeLink 의 press_button() 은 시험에서 "사람" 역할을 하는 손잡이입니다.
"""

from __future__ import annotations

import glob
import os
import shutil
import sys
import re
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from ..model import JudgeState


@dataclass
class JudgeEvent:
    """판사 칩이 보낸 한 줄.

    kind: "stat"(1초 측정값), "event"(사건), "radio"(전파 상태), "hello"(부팅 인사),
          "sig"(서명), "pubkey"(서명 공개키), "link"(연결 상태, Pi 쪽에서 만든 것)
    """

    kind: str
    ms: int = 0
    device: str = ""
    what: str = ""            # event 종류 (cut_unapproved_upload 등)
    bytes_per_sec: int = 0    # stat
    frames: int = 0
    rssi: int = 0
    state: str = ""
    device_kind: str = ""
    ampdu: int = 0            # 묶음 전송으로 받은 프레임 수 (v0.3)
    wide40: int = 0           # 40MHz 프레임 수 (v0.3)
    foreign: int = 0          # 우리 공유기가 아닌 곳으로 간 프레임 수 (v0.3)
    channel: int = 0          # radio, hello
    beacons: int = 0          # radio
    ap_state: str = ""        # radio: ok, lost, off
    hunting: bool = False     # radio
    raw: str = ""


EventCallback = Callable[[JudgeEvent], None]


def state_after(what: str) -> Optional[JudgeState]:
    """사건 이름을 보고 그 기기의 새 상태를 알려 줍니다. 상태가 안 바뀌는 사건이면 None."""
    if what.startswith("cut_") and what != "cut_not_possible_no_relay":
        return JudgeState.CUT
    if what in ("approved_by_button", "restored_by_button"):
        return JudgeState.APPROVED
    if what in ("approval_expired", "approval_revoked_by_button"):
        return JudgeState.NORMAL
    if what in ("normal", "approved", "cut"):   # STATUS 응답
        return JudgeState(what)
    return None


def parse_line(raw: str) -> Optional[JudgeEvent]:
    """판사 칩 시리얼 한 줄을 JudgeEvent 로. 모르는 줄이면 None.

    v0.2 의 짧은 STAT(8칸)과 v0.3 의 긴 STAT(11칸)을 모두 읽습니다.
    """
    raw = raw.strip()
    parts = raw.split(",")
    tag = parts[0]
    try:
        if tag == "STAT" and len(parts) >= 7:
            ev = JudgeEvent(
                kind="stat", ms=int(parts[1]), device=parts[2],
                bytes_per_sec=int(parts[3]), frames=int(parts[4]),
                rssi=int(parts[5]), state=parts[6],
                device_kind=parts[7] if len(parts) >= 8 else "", raw=raw,
            )
            if len(parts) >= 11:
                ev.ampdu, ev.wide40, ev.foreign = int(parts[8]), int(parts[9]), int(parts[10])
            if ev.state not in ("normal", "approved", "cut"):
                return None
            return ev
        if tag == "EVENT" and len(parts) >= 4:
            return JudgeEvent(kind="event", ms=int(parts[1]), device=parts[2],
                              what=parts[3], raw=raw)
        if tag == "RADIO" and len(parts) >= 6:
            return JudgeEvent(kind="radio", ms=int(parts[1]), channel=int(parts[2]),
                              beacons=int(parts[3]), ap_state=parts[4],
                              hunting=parts[5] == "1", raw=raw)
        if tag == "HELLO" and len(parts) >= 7:
            return JudgeEvent(kind="hello", ms=int(parts[1]), what=parts[3],
                              channel=int(parts[4]), state=parts[5], raw=raw)
        if tag in ("SIG", "SIGERR") and len(parts) >= 3:
            return JudgeEvent(kind="sig", what=tag, raw=raw)
        if tag == "PUBKEY" and len(parts) == 2 and len(parts[1]) == 128:
            bytes.fromhex(parts[1])
            return JudgeEvent(kind="pubkey", what=parts[1].lower(), raw=raw)
    except ValueError:
        return None
    return None


class JudgeLink:
    """공통 인터페이스. Pi 가 할 수 있는 것은 CUT, REQ, STATUS 조회뿐."""

    def __init__(self) -> None:
        self.states: dict[str, JudgeState] = {}
        self.measured_bps: dict[str, int] = {}
        self.firmware = ""          # 판사 칩 펌웨어 버전 (HELLO 에서)
        self.guard_on: Optional[bool] = None
        self.channel = 0
        self.ap_state = ""
        self.hunting = False
        self.connected = True
        self._callbacks: list[EventCallback] = []
        self._lock = threading.Lock()

    def on_event(self, cb: EventCallback) -> None:
        self._callbacks.append(cb)

    def _emit(self, ev: JudgeEvent) -> None:
        with self._lock:
            if ev.kind == "stat":
                self.states[ev.device] = JudgeState(ev.state)
                self.measured_bps[ev.device] = ev.bytes_per_sec
            elif ev.kind == "event":
                new = state_after(ev.what)
                if ev.what.startswith("boot_channel_"):
                    # 판사 칩이 (다시) 켜졌다. 끊긴 기기는 바로 뒤에 cut_latched_at_boot 로 알려 온다.
                    for name in self.states:
                        self.states[name] = JudgeState.NORMAL
                elif new is not None:
                    if ev.device == "-":      # v0.2: 버튼 한 번이 전부 승인
                        for name in self.states:
                            self.states[name] = new
                    else:
                        self.states[ev.device] = new
            elif ev.kind == "radio":
                self.channel, self.ap_state, self.hunting = ev.channel, ev.ap_state, ev.hunting
            elif ev.kind == "hello":
                self.firmware, self.channel = ev.what, ev.channel
                self.guard_on = ev.state == "on"
        for cb in list(self._callbacks):
            try:
                cb(ev)
            except Exception:  # 콜백 하나가 터져도 연결은 살려 둔다
                pass

    def state_of(self, device: str) -> JudgeState:
        with self._lock:
            return self.states.get(device, JudgeState.NORMAL)

    # ---- Pi 가 보낼 수 있는 명령 (더 안전한 쪽으로만) ----
    def cut(self, device: str) -> None:
        raise NotImplementedError

    def request(self, device: str) -> None:
        raise NotImplementedError

    def status(self) -> None:
        raise NotImplementedError

    def close(self) -> None:
        pass


_NAME_RE = re.compile(r"[a-z0-9_]{1,15}")


def _check_name(device: str) -> str:
    """기기 이름에 줄바꿈 같은 것이 섞여 다른 명령이 끼어드는 일을 막습니다."""
    if not isinstance(device, str) or not _NAME_RE.fullmatch(device):
        raise ValueError(f"not a valid device name: {device!r}")
    return device


# ---------------------------------------------------------------------------
# 진짜 보드
# ---------------------------------------------------------------------------


# judge.port 가 auto 일 때 찾아보는 이름들 (앞의 것부터). 맥은 꽂는 구멍에 따라 번호가 바뀌어서 이름을 못 박기 어렵습니다.
PORT_PATTERNS = {
    "darwin": ("/dev/cu.usbmodem*", "/dev/cu.wchusbserial*", "/dev/cu.usbserial*", "/dev/cu.SLAB_USBtoUART*"),
    "linux": ("/dev/serial/by-id/*", "/dev/ttyACM*", "/dev/ttyUSB*"),
}


def resolve_port(port: str, platform: Optional[str] = None, find: Callable[[str], list] = glob.glob) -> str:
    """judge.port 를 실제 포트 이름으로. auto 가 아니면 그대로 돌려줍니다.

    auto 인데 USB 시리얼 기기가 하나도 없거나 둘 이상이면 고르지 않고 오류를 냅니다. 엉뚱한 기기(가짜 감염 기기,
    LED 보드)를 판사 칩으로 알고 붙는 것보다 멈추는 편이 낫기 때문입니다.
    """
    if str(port).strip().lower() != "auto":
        return port
    platform = sys.platform if platform is None else platform
    patterns = PORT_PATTERNS["darwin" if platform == "darwin" else "linux"]
    for pattern in patterns:
        found = sorted(find(pattern))
        if len(found) == 1:
            return found[0]
        if len(found) > 1:
            raise OSError("judge.port is auto but more than one USB serial device is plugged in: "
                          + ", ".join(found) + ". Put the judge chip's name in judge.port")
    raise OSError("judge.port is auto but no USB serial device was found (looked for " + ", ".join(patterns) + ")")


def claim_port(ser, platform: Optional[str] = None) -> bool:
    """맥에서 연 시리얼 포트를 운영체제의 독점 모드(TIOCEXCL)로 둡니다. 걸었으면 True.

    리눅스(Pi)에서는 판사 칩 포트를 dialout 그룹만 열 수 있고 그 그룹에는 허브만 넣습니다. 맥의 USB 시리얼
    장치(/dev/cu.*)는 모든 사용자에게 열려 있어서(0666) 그 방법을 쓸 수 없습니다. 대신 허브가 포트를 잡은 뒤
    독점 모드를 걸면, 그 뒤로 root 가 아닌 프로세스가 같은 포트를 열려고 하면 운영체제가 거절합니다(EBUSY).
    pyserial 의 exclusive 는 서로 약속을 지키는 프로그램끼리만 통하는 잠금(flock)이라 이것과 다릅니다.

    한계: 허브가 꺼져 있는 동안에는 다른 프로세스가 포트를 열 수 있습니다. 그래도 판사 칩이 받는 명령은
    CUT, REQ, STATUS 뿐이라, 포트를 빼앗겨도 할 수 있는 가장 나쁜 일은 "끊기"입니다 (deploy/macos/README.md).
    리눅스에서는 걸지 않습니다 (가짜 시리얼 포트에 한 번 걸리면 다시 열 수 없게 되는 경우가 있어서).
    """
    platform = sys.platform if platform is None else platform
    if platform != "darwin":
        return False
    try:
        import fcntl
        import termios
        fcntl.ioctl(ser.fileno(), termios.TIOCEXCL)
        return True
    except Exception:
        return False


class SerialJudgeLink(JudgeLink):
    """USB 시리얼로 ESP32-S3 판사 칩에 연결. 선이 빠지면 계속 다시 붙으려 합니다.

    must_open=False (기본): 시작할 때 판사 칩이 안 꽂혀 있어도 멈추지 않고, 연결이 끊긴 상태로 시작해
    계속 다시 붙으려 합니다 (화면에는 "판사 칩과 연결이 끊겼다"고 뜹니다).
    must_open=True: 처음에 못 열면 바로 오류를 냅니다.
    """

    def __init__(self, port: str, baud: int = 115200, reconnect_sec: float = 2.0, must_open: bool = False):
        super().__init__()
        import serial  # pyserial. 없으면 여기서 ImportError
        self._serial_mod = serial
        self._port, self._baud = port, baud
        self._reconnect_sec = reconnect_sec
        self._ser = None
        self._write_lock = threading.Lock()
        self._stop = threading.Event()
        self.connected = False
        try:
            self._open()
        except Exception:
            if must_open:
                raise
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()

    def _open(self) -> None:
        ser = self._serial_mod.Serial()
        # auto 면 열 때마다 다시 찾는다 (뺐다 꽂으면 이름이 바뀔 수 있다)
        ser.port, ser.baudrate, ser.timeout = resolve_port(self._port), self._baud, 1
        # 포트를 열 때 DTR/RTS 가 움직이면 ESP32 가 재부팅될 수 있어서 꺼 둔다
        ser.dtr = False
        ser.rts = False
        try:
            ser.exclusive = True       # 허브가 잡고 있는 동안 다른 프로세스가 같은 선을 열지 못하게 (리눅스, 맥)
        except (ValueError, AttributeError):
            pass
        ser.open()
        claim_port(ser)                # 맥: 운영체제의 독점 모드 (포트가 모든 사용자에게 열려 있어서)
        self._ser = ser
        self.connected = True
        self._emit(JudgeEvent(kind="link", what="link_up"))

    def _read_loop(self) -> None:
        while not self._stop.is_set():
            if self._ser is None:
                try:
                    self._open()
                    self.status()
                except Exception:
                    self._stop.wait(self._reconnect_sec)
                continue
            try:
                raw = self._ser.readline().decode("utf-8", errors="replace").strip()
            except Exception:
                # 판사 칩과의 연결이 끊어졌다. 화면에 알릴 수 있게 사건으로 올린다.
                try:
                    self._ser.close()
                except Exception:
                    pass
                self._ser = None
                self.connected = False
                if self._stop.is_set():
                    break                      # 우리가 닫은 것: 알릴 일이 아니다
                self._emit(JudgeEvent(kind="link", what="link_lost"))
                continue
            if raw:
                ev = parse_line(raw)
                if ev is not None:
                    self._emit(ev)

    def _send(self, line: str) -> None:
        with self._write_lock:
            if self._ser is None:
                raise ConnectionError("not connected to the judge chip")
            self._ser.write((line + "\n").encode("ascii"))

    def cut(self, device: str) -> None:
        self._send(f"CUT {_check_name(device)}")

    def request(self, device: str) -> None:
        self._send(f"REQ {_check_name(device)}")

    def status(self) -> None:
        self._send("STATUS")

    def close(self) -> None:
        self._stop.set()
        try:
            if self._ser is not None:
                self._ser.close()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# 시뮬레이터 (보드에 올라가는 C 코드를 PC 에서 그대로 실행)
# ---------------------------------------------------------------------------

def find_sim_binary() -> Optional[Path]:
    """judge_sim 실행 파일 위치. 환경변수 COMPANION_JUDGE_SIM 이 먼저입니다."""
    env = os.environ.get("COMPANION_JUDGE_SIM")
    if env and Path(env).exists():
        return Path(env)
    here = Path(__file__).resolve()
    for parent in here.parents:
        cand = parent / "firmware" / "host" / "judge_sim"
        if cand.exists():
            return cand
    return None


def build_sim() -> Optional[Path]:
    """시뮬레이터를 (필요하면) make 로 빌드합니다. 컴파일러가 없으면 있는 것을 그대로 씁니다.

    make 는 펌웨어 소스가 바뀌었을 때만 다시 컴파일하므로, 시험이 옛 실행 파일로 도는 일을 막아 줍니다.
    """
    if os.environ.get("COMPANION_JUDGE_SIM"):
        return find_sim_binary()
    here = Path(__file__).resolve()
    for parent in here.parents:
        host = parent / "firmware" / "host"
        if (host / "Makefile").exists():
            if shutil.which("make") and shutil.which("cc"):
                subprocess.run(["make", "-C", str(host), "judge_sim"], capture_output=True, check=False)
            break
    return find_sim_binary()


class SimJudgeLink(JudgeLink):
    """판사 칩 시뮬레이터에 연결합니다. 시간은 advance() 로 직접 흘려보냅니다.

    devices: [(이름, 종류, MAC, 릴레이 채널 또는 -1, 기준 B/s, 연속 초, 침묵 초)] 를 주면
             그 기기 목록으로 시작하고, 안 주면 시뮬레이터의 예시 기기 4개를 씁니다.
    options: judge_sim 옵션. 예: guard=True, scope="all", move="cut", silence="cut", channel=6
    """

    def __init__(self, binary: Optional[Path] = None, devices: Optional[list[tuple]] = None,
                 **options) -> None:
        super().__init__()
        binary = binary or build_sim()
        if binary is None:
            raise FileNotFoundError(
                "judge_sim not found. Build it first with `make -C firmware/host`.")
        args = [str(binary)]
        for key, value in options.items():
            if isinstance(value, bool):
                value = int(value)
            args += [f"--{key.replace('_', '-')}", str(value)]
        for d in devices or []:
            name, kind, mac, relay, thresh, sustain, silent = d
            args += ["--dev", f"{name}:{kind}:{mac.replace(':', '-')}:{relay}:{thresh}:{sustain}:{silent}"]
        self.relay_power: dict[int, bool] = {}
        self.led_modes: dict[int, int] = {}
        self.radio_channel = 0
        self.now_ms = 0
        self.lines: list[str] = []          # 판사가 내보낸 모든 줄 (시험에서 확인용)
        self._air: dict[str, str] = {}      # 기기별로 마지막에 알려 준 전파 상태
        self._io_lock = threading.Lock()
        self._closed = False
        self._proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      text=True, bufsize=1)
        self._read_until_ok()

    # ---- 시뮬레이터와 한 줄씩 주고받기 ----
    def _read_until_ok(self) -> None:
        assert self._proc.stdout is not None
        while True:
            line = self._proc.stdout.readline()
            if not line:
                raise RuntimeError("judge_sim ended unexpectedly")
            line = line.rstrip("\n")
            if line == "#OK":
                return
            self._handle_line(line)

    def _handle_line(self, line: str) -> None:
        if line.startswith("#"):
            parts = line[1:].split(",")
            if parts[0] == "RELAY":
                self.relay_power[int(parts[1])] = parts[2] == "1"
            elif parts[0] == "LED":
                self.led_modes[int(parts[1])] = int(parts[2])
            elif parts[0] == "CH":
                self.radio_channel = int(parts[1])
            elif parts[0] == "T":
                self.now_ms = int(parts[1])
            elif parts[0] in ("ERR", "INIT_ERROR"):
                raise RuntimeError(f"judge_sim: {line}")
            return
        self.lines.append(line)
        ev = parse_line(line)
        if ev is not None:
            self._emit(ev)

    def _cmd(self, line: str) -> None:
        with self._io_lock:
            if self._closed:
                raise ConnectionError("the connection to the judge chip simulator is closed")
            assert self._proc.stdin is not None
            self._proc.stdin.write(line + "\n")
            self._proc.stdin.flush()
            self._read_until_ok()

    # ---- Pi 가 보낼 수 있는 명령 ----
    def cut(self, device: str) -> None:
        self._cmd(f"CUT {_check_name(device)}")

    def request(self, device: str) -> None:
        self._cmd(f"REQ {_check_name(device)}")

    def status(self) -> None:
        self._cmd("STATUS")

    def send_raw_line(self, line: str) -> None:
        """시험용: Pi 가 장악됐다고 치고 아무 줄이나 보내 봅니다."""
        if "\n" in line or line.startswith("!"):
            raise ValueError("only a single line of serial input can be sent")
        self._cmd(line)

    # ---- 시험 손잡이: 시간, 전파, 사람 ----
    def advance(self, ms: int) -> None:
        self._cmd(f"!t {int(ms)}")

    def set_air(self, device: str, bytes_per_sec: int, channel: Optional[int] = None,
                bssid: Optional[str] = None) -> None:
        """기기가 초당 bytes_per_sec 바이트를 계속 내보내게 합니다. channel 을 안 주면 공유기 채널."""
        cmd = f"!air {_check_name(device)} {int(bytes_per_sec)}"
        if channel is not None or bssid is not None:
            cmd += f" {int(channel or 0)}"
        if bssid is not None:
            cmd += f" {bssid}"
        if self._air.get(device) == cmd:
            return                          # 바뀐 것이 없으면 다시 보내지 않는다
        self._air[device] = cmd
        self._cmd(cmd)

    def set_ap(self, channel: Optional[int], interval_ms: int = 102, csa: Optional[int] = None) -> None:
        """공유기 비컨의 채널. None 이면 공유기가 꺼진 것."""
        cmd = f"!ap {channel if channel else 'off'} {int(interval_ms)}"
        if csa:
            cmd += f" {int(csa)}"
        self._cmd(cmd)

    def set_leak(self, on: bool) -> None:
        """옆 채널의 신호가 새어 들리는 상황을 흉내 냅니다."""
        self._cmd(f"!leak {int(on)}")

    def set_relay_stuck(self, on: bool) -> None:
        """릴레이 고장을 흉내 냅니다: 끊어도 기기가 계속 켜져 있음."""
        self._cmd(f"!stuck {int(on)}")

    def press_button(self, long: bool = False) -> None:
        """사람이 판사 박스의 승인 버튼을 누릅니다."""
        self._cmd("!btn long" if long else "!btn short")

    def reboot(self) -> None:
        self._air.clear()                   # 시뮬레이터도 재부팅 때 전파 상태를 비운다
        self._cmd("!reboot")

    def wipe_storage(self) -> None:
        """시험용: 칩에 저장된 값을 지웁니다 (누가 다운로드 모드로 저장소를 지운 상황)."""
        self._cmd("!wipe")

    def events(self, what_prefix: str = "") -> list[str]:
        """지금까지의 사건을 "기기:사건" 목록으로."""
        out = []
        for line in self.lines:
            ev = parse_line(line)
            if ev and ev.kind == "event" and ev.what.startswith(what_prefix):
                out.append(f"{ev.device}:{ev.what}")
        return out

    def close(self) -> None:
        with self._io_lock:                 # 다른 스레드가 명령을 주고받는 중이면 끝나기를 기다린다
            if self._closed:
                return
            self._closed = True
            try:
                if self._proc.poll() is None:
                    assert self._proc.stdin is not None
                    self._proc.stdin.write("!quit\n")
                    self._proc.stdin.flush()
                    self._proc.wait(timeout=2)
            except Exception:
                self._proc.kill()
            for pipe in (self._proc.stdin, self._proc.stdout):
                try:
                    if pipe is not None:
                        pipe.close()
                except OSError:
                    pass


# ---------------------------------------------------------------------------
# 순수 파이썬 흉내 (컴파일러가 없을 때)
# ---------------------------------------------------------------------------


class FakeJudgeLink(JudgeLink):
    """판사 칩의 핵심 규칙을 파이썬으로 따라 한 것. 전파 기능(채널 훑기 등)은 없습니다.

    devices: {이름: (기준 B/s, 연속 초, 릴레이 있음 여부)}
    시간은 SimJudgeLink 처럼 advance() 로 흘려보냅니다.
    """

    MIN_REQ_SHOW_MS = 1000

    def __init__(self, devices: dict[str, tuple], guard_enabled: bool = True,
                 approve_sec: int = 300, request_timeout_sec: int = 30,
                 req_limit: int = 4, req_window_sec: int = 600, scope: str = "scoped",
                 kinds: Optional[dict[str, str]] = None) -> None:
        super().__init__()
        self._cfg: dict[str, tuple[int, int, bool]] = {}
        for name, v in devices.items():
            _check_name(name)
            thr, sustain = int(v[0]), int(v[1])
            has_relay = bool(v[2]) if len(v) > 2 else True
            self._cfg[name] = (thr, sustain, has_relay)
            self.states[name] = JudgeState.NORMAL
            self.measured_bps[name] = 0
        self.guard_on = guard_enabled
        self.firmware = "fake-0.3"
        self.approve_ms = approve_sec * 1000
        self.request_timeout_ms = request_timeout_sec * 1000
        self.req_limit, self.req_window_ms = req_limit, req_window_sec * 1000
        self.scope = scope
        self.kinds = kinds or {}
        self.now_ms = 1000
        self._sec_start = self.now_ms
        self._air: dict[str, int] = {n: 0 for n in self._cfg}
        self._acc: dict[str, float] = {n: 0.0 for n in self._cfg}   # 이번 1초 동안 쌓인 바이트
        self._over: dict[str, int] = {n: 0 for n in self._cfg}
        self._approved_until: dict[str, int] = {}
        self._req_count: dict[str, int] = {n: 0 for n in self._cfg}
        self._req_start: dict[str, int] = {}
        self._pending: Optional[str] = None
        self._pending_since = 0
        self._latched: set[str] = set()
        self._ignored = 0
        self.relay_power: dict[str, bool] = {n: True for n, c in self._cfg.items() if c[2]}
        self.lines: list[str] = []
        self.channel = 6
        self.boot_count = 1
        self._hello()
        self._event("-", f"boot_channel_6_guard_{'on' if guard_enabled else 'off'}")

    # ---- 내부 ----
    def _hello(self) -> None:
        line = (f"HELLO,{self.now_ms},judge,{self.firmware},{self.channel},"
                f"{'on' if self.guard_on else 'off'},{len(self._cfg)},{self.boot_count}")
        self.lines.append(line)
        ev = parse_line(line)
        if ev is not None:
            self._emit(ev)

    def _event(self, device: str, what: str) -> None:
        line = f"EVENT,{self.now_ms},{device},{what}"
        self.lines.append(line)
        self._emit(JudgeEvent("event", self.now_ms, device, what, raw=line))

    def _do_cut(self, name: str, why: str) -> None:
        if self.states[name] == JudgeState.CUT:
            return
        self.states[name] = JudgeState.CUT
        self._over[name] = 0
        self.relay_power[name] = False
        self._latched.add(name)
        self._event(name, why)
        if self.scope == "scoped" and self._pending is not None:
            p, self._pending = self._pending, None
            self._event(p, "approval_cancelled")

    def _approve(self, name: str) -> None:
        if self.states[name] == JudgeState.CUT:
            self.relay_power[name] = True
            self._latched.discard(name)
            self._event(name, "restored_by_button")
        self.states[name] = JudgeState.APPROVED
        self._approved_until[name] = self.now_ms + self.approve_ms
        self._over[name] = 0
        self._event(name, "approved_by_button")

    def _second(self) -> None:
        self._ignored = 0
        for name, (thr, sustain, has_relay) in self._cfg.items():
            bps = int(self._acc[name])
            self._acc[name] = 0.0
            self.measured_bps[name] = bps
            if self.states[name] == JudgeState.APPROVED and self.now_ms >= self._approved_until[name]:
                self.states[name] = JudgeState.NORMAL
                self._over[name] = 0
                self._event(name, "approval_expired")
            if self.states[name] == JudgeState.NORMAL:
                self._over[name] = min(self._over[name] + 1, 255) if bps > thr else 0
                if self._over[name] >= sustain:
                    if not has_relay:
                        if self._over[name] == sustain:
                            self._event(name, "alert_unapproved_upload")
                    elif self.guard_on:
                        self._do_cut(name, "cut_unapproved_upload")
                    elif self._over[name] == sustain:
                        self._event(name, "would_cut_learn_mode")
            line = (f"STAT,{self.now_ms},{name},{bps},{bps // 1000},-48,"
                    f"{self.states[name].value},{self.kinds.get(name, 'device')},0,0,0")
            self._emit(JudgeEvent("stat", self.now_ms, name, bytes_per_sec=bps, frames=bps // 1000,
                                  rssi=-48, state=self.states[name].value,
                                  device_kind=self.kinds.get(name, "device"), raw=line))
        if self._pending and self.now_ms - self._pending_since >= self.request_timeout_ms:
            p, self._pending = self._pending, None
            self._event(p, "approval_timeout")

    # ---- Pi 명령 ----
    def cut(self, device: str) -> None:
        if device not in self._cfg:
            return self._ignored_command()
        if not self._cfg[device][2]:
            return self._event(device, "cut_not_possible_no_relay")
        self._do_cut(device, "cut_by_pi_request")

    def request(self, device: str) -> None:
        if device not in self._cfg:
            return self._ignored_command()
        if self.scope == "scoped" and (self._pending is not None or
                                       JudgeState.CUT in self.states.values()):
            return self._event(device, "req_busy")
        if self.req_limit > 0:
            if self._req_count[device] == 0 or \
                    self.now_ms - self._req_start.get(device, 0) >= self.req_window_ms:
                self._req_start[device] = self.now_ms
                self._req_count[device] = 0
            if self._req_count[device] >= self.req_limit:
                return self._event(device, "req_rate_limited")
            self._req_count[device] += 1
        self._pending, self._pending_since = device, self.now_ms
        self._event(device, "approval_requested")

    def status(self) -> None:
        self._hello()
        for name, st in list(self.states.items()):
            self._event(name, st.value)

    def _ignored_command(self) -> None:
        if self._ignored < 3:
            self._ignored += 1
            self._event("-", "ignored_command")

    def send_raw_line(self, line: str) -> None:
        """시험용: Pi 가 장악됐다고 치고 아무 줄이나 보내 봅니다."""
        parts = line.strip().split()
        if len(parts) == 2 and parts[0] == "CUT":
            self.cut(parts[1])
        elif len(parts) == 2 and parts[0] == "REQ":
            self.request(parts[1])
        elif parts == ["STATUS"]:
            self.status()
        elif parts:
            self._ignored_command()   # APPROVE, RESTORE 같은 명령은 없다

    # ---- 시험 손잡이 ----
    def set_air(self, device: str, bytes_per_sec: int, channel: Optional[int] = None,
                bssid: Optional[str] = None) -> None:
        self._air[device] = int(bytes_per_sec)

    def advance(self, ms: int) -> None:
        end = self.now_ms + int(ms)
        while self.now_ms < end:
            nxt = min(end, self._sec_start + 1000)
            for name, bps in self._air.items():
                if self.states[name] == JudgeState.CUT and self._cfg[name][2]:
                    continue          # 전원이 끊긴 기기는 조용하다
                self._acc[name] += bps * (nxt - self.now_ms) / 1000.0
            self.now_ms = nxt
            if self.now_ms - self._sec_start >= 1000:
                self._sec_start += 1000
                self._second()

    def press_button(self, long: bool = False) -> None:
        if long:
            if self._pending is not None:
                p, self._pending = self._pending, None
                self._event(p, "approval_cancelled")
            for name, st in self.states.items():
                if st == JudgeState.APPROVED:
                    self.states[name] = JudgeState.NORMAL
                    self._over[name] = 0
                    self._event(name, "approval_revoked_by_button")
            return
        if self.scope == "all":
            self._pending = None
            for name in self._cfg:
                self._approve(name)
            return
        cut = [n for n, st in self.states.items() if st == JudgeState.CUT]
        if cut:
            for name in cut:
                self._approve(name)
        elif self._pending is not None:
            if self.now_ms - self._pending_since < self.MIN_REQ_SHOW_MS:
                return self._event(self._pending, "press_too_early")
            p, self._pending = self._pending, None
            self._approve(p)
        else:
            self._event("-", "button_no_target")

    def reboot(self) -> None:
        """재부팅. 끊긴 기기는 계속 끊겨 있습니다."""
        self._pending = None
        self._air = {n: 0 for n in self._cfg}
        self._acc = {n: 0.0 for n in self._cfg}
        self._sec_start = self.now_ms
        self._req_count = {n: 0 for n in self._cfg}
        self.boot_count += 1
        self._hello()
        self._event("-", f"boot_channel_6_guard_{'on' if self.guard_on else 'off'}")
        for name in self._cfg:
            self._over[name] = 0
            if name in self._latched:
                self.states[name] = JudgeState.CUT
                self._event(name, "cut_latched_at_boot")
            else:
                self.states[name] = JudgeState.NORMAL

    def events(self, what_prefix: str = "") -> list[str]:
        out = []
        for line in self.lines:
            ev = parse_line(line)
            if ev and ev.kind == "event" and ev.what.startswith(what_prefix):
                out.append(f"{ev.device}:{ev.what}")
        return out
