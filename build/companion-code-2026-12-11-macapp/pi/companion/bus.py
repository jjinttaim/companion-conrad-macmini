"""권력 사이의 통신: 누가 무엇을 말하고 들을 수 있는지를 한곳에서 강제합니다.

행정, 감사, 화면은 Pi 안의 서로 다른 프로세스이고, 허브(hub.py)가 연 유닉스 소켓으로만
이야기합니다. 이 파일의 규칙표(PUBLISH, SUBSCRIBE)가 "보는 정보 나누기"의 프로그램 쪽 구현입니다.

- 감사는 판사 칩의 측정값과 행정의 "행동 코드"만 들을 수 있습니다. 사용자의 말(user.say)이나
  캐릭터의 대사(exec.say) 같은 글자는 구독 자체가 거절됩니다.
- 감사에게 가는 메시지는 한 번 더 걸러서(sanitize_for_audit) 숫자와 정해진 낱말만 남깁니다.
- 판사 칩에 보낼 명령(judge.cmd)은 행정과 감사만 낼 수 있고, 허브가 CUT, REQ, STATUS 인지 다시 확인합니다.

한계도 분명히 적어 둡니다. 이것은 같은 Pi 안의 소프트웨어 규칙이라, Pi 가 통째로 장악되면
함께 무너집니다. 그때를 맡는 것이 판사 칩입니다 (판사 칩은 이 버스를 믿지 않고 전파를 직접 잽니다).

메시지는 한 줄짜리 JSON 입니다.
    보내는 쪽 → 허브:  {"op":"hello","role":"audit"} / {"op":"sub","pattern":"judge.stat"}
                        {"op":"pub","topic":"audit.verdict","payload":{...}}
    허브 → 받는 쪽:    {"op":"msg","topic":"judge.stat","payload":{..., "_from":"hub"}}
"""

from __future__ import annotations

import json
import logging
import os
import queue
import re
import socket
import struct
import sys
import threading
import time
from typing import Callable, Optional

from .model import ExecAction, JudgeState

Handler = Callable[[str, dict], None]
log = logging.getLogger("companion.bus")

ROLES = ("hub", "exec", "audit", "screen", "app", "tool")

# 역할별로 낼 수 있는 주제
PUBLISH: dict[str, tuple[str, ...]] = {
    "hub": ("judge.*", "state.*", "hub.*", "case.*"),
    "exec": ("exec.*", "home.*", "judge.cmd"),
    "audit": ("audit.*", "judge.cmd"),
    "screen": ("user.say",),
    # 맥 앱(appgate): 사람이 앱에 친 글을 행정에게 전하는 것, 그리고 "AI 연결" 버튼의 봉인된 덩어리(행정만 열 수 있음).
    # judge.cmd 는 없습니다. 감사 설정을 바꾸거나 끊긴 기기를 되살리는 주제는 버스에 아예 없고,
    # 되살리기는 판사 박스의 버튼으로만 합니다.
    "app": ("user.say", "user.ai_connect"),
    "tool": ("user.say",),
}
# 역할별로 들을 수 있는 주제. 감사 줄에 글자가 실리는 주제가 없다는 것이 핵심입니다.
# 행정과 화면은 audit.verdict 만 듣고 audit.window(감사자가 보는 숫자 12개 그대로)는 듣지 못합니다.
SUBSCRIBE: dict[str, tuple[str, ...]] = {
    "hub": ("*",),
    "exec": ("judge.*", "audit.verdict", "state.*", "hub.*", "user.say", "user.ai_connect"),
    # judge.devices: 판사 칩이 알려 준 기기 목록 (버튼으로 등록한 기기 포함). 이름, MAC, 칸, 기준 숫자뿐입니다.
    "audit": ("judge.stat", "judge.event", "judge.radio", "judge.devices", "exec.intent"),
    "screen": ("state.*", "exec.say", "exec.health", "exec.findings", "home.*", "audit.verdict",
               "audit.health", "judge.event", "judge.radio", "judge.devices", "hub.*"),
    # 맥 앱은 화면이 듣는 것에 더해 기록과 그래프에 쓸 것(사람의 말, 행정의 행동 코드, 판사 칩의 측정값과 연결
    # 상태)을 듣습니다. 화면과 같이 audit.window(감사자가 보는 숫자 12개)는 듣지 못합니다.
    "app": ("state.*", "user.say", "exec.say", "exec.intent", "exec.health", "exec.findings", "exec.ai", "home.*",
            "audit.verdict", "audit.health", "judge.stat", "judge.event", "judge.radio", "judge.link",
            "judge.hello", "judge.devices", "hub.*"),
    "tool": ("*",),
}

MAX_LINE = 64 * 1024
_NAME = re.compile(r"[a-z0-9_]{1,15}")
_WORD = re.compile(r"[a-z0-9_]{1,48}")


def topic_matches(pattern: str, topic: str) -> bool:
    if pattern == "*" or pattern == topic:
        return True
    return pattern.endswith(".*") and topic.startswith(pattern[:-1])


def _allowed(table: dict[str, tuple[str, ...]], role: str, topic: str) -> bool:
    return any(topic_matches(p, topic) for p in table.get(role, ()))


def _pattern_allowed(role: str, pattern: str) -> bool:
    """구독 무늬가 그 역할에 허용된 범위 안에 온전히 들어가는가."""
    for allowed in SUBSCRIBE.get(role, ()):
        if allowed == "*" or allowed == pattern:
            return True
        if allowed.endswith(".*") and pattern.startswith(allowed[:-1]):
            return True
    return False


def _int(v, lo: int = -(2 ** 31), hi: int = 2 ** 31 - 1) -> int:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return 0
    return int(max(lo, min(hi, v)))


def sanitize_for_audit(topic: str, payload: dict, device_names: set[str]) -> Optional[dict]:
    """감사에게 갈 메시지에서 숫자와 정해진 낱말만 남깁니다. 남길 수 없으면 None (전달 안 함)."""
    dev = payload.get("device", "")
    if not isinstance(dev, str):
        return None
    if topic == "judge.stat":
        state = payload.get("state")
        if dev not in device_names or state not in {s.value for s in JudgeState}:
            return None
        return {"device": dev, "state": state, "bps": _int(payload.get("bps"), 0),
                "frames": _int(payload.get("frames"), 0), "rssi": _int(payload.get("rssi")),
                "ampdu": _int(payload.get("ampdu"), 0), "wide40": _int(payload.get("wide40"), 0),
                "foreign": _int(payload.get("foreign"), 0), "ms": _int(payload.get("ms"), 0, 2 ** 32)}
    if topic == "judge.event":
        what = payload.get("what")
        if not (dev in device_names or dev == "-") or not isinstance(what, str) or not _WORD.fullmatch(what):
            return None
        return {"device": dev, "what": what, "ms": _int(payload.get("ms"), 0, 2 ** 32)}
    if topic == "judge.radio":
        ap = payload.get("ap_state")
        if ap not in ("ok", "lost", "off"):
            return None
        return {"channel": _int(payload.get("channel"), 0, 14), "beacons": _int(payload.get("beacons"), 0),
                "ap_state": ap, "hunting": bool(payload.get("hunting")),
                "ms": _int(payload.get("ms"), 0, 2 ** 32)}
    if topic == "judge.devices":
        from .enrolled import clean_items      # 순환 import 를 피해 여기서
        items = clean_items(payload.get("devices"))
        return None if items is None else {"devices": items}
    if topic == "exec.intent":
        action = payload.get("action")
        if dev not in device_names or action not in {a.value for a in ExecAction}:
            return None
        return {"device": dev, "action": action, "approved": bool(payload.get("approved"))}
    return None


class Bus:
    """프로세스가 쓰는 창구. 구현은 LocalBus.as_role() 과 SocketBus 둘입니다."""

    role = ""

    def publish(self, topic: str, payload: Optional[dict] = None) -> bool:
        raise NotImplementedError

    def subscribe(self, pattern: str, handler: Handler) -> None:
        raise NotImplementedError

    def close(self) -> None:
        pass


class BusDenied(Exception):
    """그 역할에 허용되지 않은 주제를 내거나 들으려 했다."""


class LocalBus:
    """메시지를 나눠 주는 중심. 한 프로세스 안에서 그대로 쓰거나(시험, 데모), BusServer 가 감싸서 씁니다."""

    def __init__(self, device_names: Optional[set[str]] = None):
        self.device_names = set(device_names or ())
        self._subs: list[tuple[str, str, Handler]] = []       # (역할, 무늬, 받는 함수)
        self._lock = threading.RLock()
        self.dropped = 0                                      # 규칙에 걸려 전달하지 않은 메시지 수

    def as_role(self, role: str) -> "RoleBus":
        if role not in ROLES:
            raise BusDenied(f"unknown role: {role}")
        return RoleBus(self, role)

    def _subscribe(self, role: str, pattern: str, handler: Handler) -> None:
        if not _pattern_allowed(role, pattern):
            raise BusDenied(f"{role} may not listen to {pattern}")
        with self._lock:
            self._subs.append((role, pattern, handler))

    def _unsubscribe_handler(self, handler: Handler) -> None:
        with self._lock:
            self._subs = [s for s in self._subs if s[2] is not handler]

    def _publish(self, role: str, topic: str, payload: Optional[dict]) -> bool:
        if not _allowed(PUBLISH, role, topic):
            self.dropped += 1
            raise BusDenied(f"{role} may not publish {topic}")
        payload = dict(payload or {})
        payload["_from"] = role                 # 누가 냈는지는 버스가 적는다 (보내는 쪽이 속일 수 없음)
        with self._lock:
            subs = list(self._subs)
        for sub_role, pattern, handler in subs:
            if not topic_matches(pattern, topic):
                continue
            out = payload
            if sub_role == "audit":
                clean = sanitize_for_audit(topic, payload, self.device_names)
                if clean is None:
                    self.dropped += 1
                    continue
                out = clean
            try:
                handler(topic, dict(out))
            except Exception:                   # 받는 쪽 하나가 터져도 나머지에게는 전달한다
                log.exception("handler failed for %s", topic)
        return True


class RoleBus(Bus):
    """한 역할의 권한으로 LocalBus 를 쓰는 창구."""

    def __init__(self, core: LocalBus, role: str):
        self._core = core
        self.role = role
        self._handlers: list[Handler] = []

    def publish(self, topic: str, payload: Optional[dict] = None) -> bool:
        return self._core._publish(self.role, topic, payload)

    def subscribe(self, pattern: str, handler: Handler) -> None:
        self._core._subscribe(self.role, pattern, handler)
        self._handlers.append(handler)

    def close(self) -> None:
        for h in self._handlers:
            self._core._unsubscribe_handler(h)
        self._handlers.clear()


# ---------------------------------------------------------------------------
# 유닉스 소켓: 허브 쪽 (BusServer)
# ---------------------------------------------------------------------------

class _Conn:
    def __init__(self, sock: socket.socket):
        self.sock = sock
        self.role = ""
        self.view: Optional[RoleBus] = None
        self.out: "queue.Queue[Optional[bytes]]" = queue.Queue(maxsize=2000)
        self.alive = True

    def send(self, obj: dict) -> None:
        try:
            self.out.put_nowait((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
        except queue.Full:                      # 너무 느린 상대: 밀린 것은 버린다 (허브가 멈추면 안 됨)
            pass


# macOS(와 BSD)에서 상대 프로세스의 사용자를 묻는 값. <sys/un.h> 의 SOL_LOCAL, LOCAL_PEERCRED 이고
# 답은 struct xucred { u_int cr_version; uid_t cr_uid; short cr_ngroups; gid_t cr_groups[16]; } 입니다.
_SOL_LOCAL = 0
_LOCAL_PEERCRED = getattr(socket, "LOCAL_PEERCRED", 0x001)
_XUCRED_SIZE = struct.calcsize("2Ih16I")        # macOS 에서 76 바이트
_XUCRED_VERSION = 0


def _xucred_uid(raw: bytes) -> Optional[int]:
    """struct xucred 에서 사용자 번호를 꺼냅니다. 모양이 다르면 None (모르면 거절하는 쪽으로)."""
    if len(raw) < 8:
        return None
    version, uid = struct.unpack("2I", raw[:8])
    if version != _XUCRED_VERSION:
        return None
    return uid


def _peer_uid(sock: socket.socket, platform: Optional[str] = None) -> Optional[int]:
    """소켓 건너편 프로세스의 사용자 번호를 운영체제에 묻습니다. 리눅스는 SO_PEERCRED, 맥은 LOCAL_PEERCRED.

    알아내지 못하면 None 을 돌려주고, 부르는 쪽은 그 접속에 어떤 역할도 주지 않습니다.
    """
    platform = sys.platform if platform is None else platform
    try:
        if platform == "darwin" or platform.startswith(("freebsd", "openbsd", "netbsd")):
            return _xucred_uid(sock.getsockopt(_SOL_LOCAL, _LOCAL_PEERCRED, _XUCRED_SIZE))
        creds = sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        _pid, uid, _gid = struct.unpack("3i", creds)
        return uid
    except (AttributeError, OSError, struct.error):
        return None


def uid_roles_from_users(users: Optional[dict]) -> Optional[dict[int, set[str]]]:
    """설정의 bus.users ({역할: 리눅스 사용자 이름 또는 이름 목록})를 BusServer 가 쓰는 표로 바꿉니다.

    비어 있으면 None (개발용: 접속한 쪽이 말한 역할을 믿음). 없는 사용자 이름이 있으면 KeyError 를
    그대로 냅니다. 조용히 넘어가면 "분리해 둔 줄 알았는데 아니었다"가 되기 때문입니다.
    """
    if not users:
        return None
    import pwd

    table: dict[int, set[str]] = {}
    for role, names in users.items():
        if role not in ROLES or role == "hub":
            raise ValueError(f"bus.users: unknown role {role} (roles: exec, audit, screen, app, tool)")
        for name in ([names] if isinstance(names, str) else list(names or [])):
            uid = pwd.getpwnam(str(name)).pw_uid
            table.setdefault(uid, set()).add(role)
    return table


class BusServer:
    """허브가 여는 소켓. 접속한 프로세스마다 역할을 정하고, 그 역할의 권한으로만 통신하게 합니다.

    uid_roles: {리눅스 사용자 번호: {허용 역할}}. 주면 접속한 프로세스의 사용자 번호를 운영체제에
               물어서(리눅스 SO_PEERCRED, 맥 LOCAL_PEERCRED) 그 사용자에게 허용된 역할만 받습니다. 행정과 감사를 서로 다른
               리눅스 사용자로 돌리면, 한쪽이 다른 쪽 행세를 할 수 없습니다 (deploy/ 참고).
               안 주면 접속한 쪽이 말한 역할을 그대로 믿습니다 (개발용).
    allowed_roles: 주면 소켓으로는 이 역할들만 줍니다. `python -m companion run` 처럼 행정, 감사, 화면이
               이미 같은 프로세스 안에 있을 때, 바깥에서는 도구 역할(say, monitor)로만 붙게 합니다.
    """

    def __init__(self, core: LocalBus, path: str, uid_roles: Optional[dict[int, set[str]]] = None,
                 allowed_roles: Optional[set[str]] = None):
        self.core = core
        self.path = path
        self.uid_roles = uid_roles
        self.allowed_roles = set(allowed_roles) if allowed_roles is not None else None
        self._sock: Optional[socket.socket] = None
        self._conns: list[_Conn] = []
        self._lock = threading.Lock()
        self._stop = threading.Event()

    def start(self) -> None:
        if os.path.exists(self.path):
            os.unlink(self.path)
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.bind(self.path)
        os.chmod(self.path, 0o660)
        s.listen(16)
        s.settimeout(0.5)
        self._sock = s
        threading.Thread(target=self._accept_loop, name="bus-accept", daemon=True).start()

    def _accept_loop(self) -> None:
        assert self._sock is not None
        while not self._stop.is_set():
            try:
                c, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            conn = _Conn(c)
            with self._lock:
                self._conns.append(conn)
            threading.Thread(target=self._reader, args=(conn,), daemon=True).start()
            threading.Thread(target=self._writer, args=(conn,), daemon=True).start()

    def _writer(self, conn: _Conn) -> None:
        while conn.alive:
            data = conn.out.get()
            if data is None:
                break
            try:
                conn.sock.sendall(data)
            except OSError:
                break
        self._drop(conn)

    def _drop(self, conn: _Conn) -> None:
        if not conn.alive:
            return
        conn.alive = False
        if conn.view is not None:
            conn.view.close()
        try:
            conn.out.put_nowait(None)
        except queue.Full:
            pass
        try:
            conn.sock.shutdown(socket.SHUT_RDWR)   # 다른 스레드가 recv 중이어도 상대가 끊김을 알게 한다
        except OSError:
            pass
        try:
            conn.sock.close()
        except OSError:
            pass
        with self._lock:
            if conn in self._conns:
                self._conns.remove(conn)

    def _reader(self, conn: _Conn) -> None:
        buf = b""
        try:
            while conn.alive:
                chunk = conn.sock.recv(4096)
                if not chunk:
                    break
                buf += chunk
                if len(buf) > MAX_LINE and b"\n" not in buf:
                    conn.send({"op": "error", "code": "line_too_long"})
                    break
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    if line.strip():
                        self._handle(conn, line)
        except OSError:
            pass
        self._drop(conn)

    def _handle(self, conn: _Conn, line: bytes) -> None:
        try:
            msg = json.loads(line.decode("utf-8"))
            op = msg["op"]
        except (ValueError, KeyError, TypeError, UnicodeDecodeError):
            conn.send({"op": "error", "code": "bad_json"})
            return
        if op == "hello":
            role = msg.get("role")
            # 허브 역할은 소켓으로 줄 수 없다. 허브는 이 서버와 같은 프로세스 안에만 있고, 그 역할을 얻으면
            # 판사 칩이 보낸 것처럼 꾸민 측정값을 낼 수 있기 때문이다.
            if role not in ROLES or role == "hub" or conn.view is not None:
                conn.send({"op": "error", "code": "role_denied"})
                return
            if self.allowed_roles is not None and role not in self.allowed_roles:
                conn.send({"op": "error", "code": "role_denied"})
                return
            if self.uid_roles is not None:
                uid = _peer_uid(conn.sock)
                if uid is None or role not in self.uid_roles.get(uid, set()):
                    conn.send({"op": "error", "code": "role_denied"})
                    return
            conn.role = role
            conn.view = self.core.as_role(role)
            conn.send({"op": "welcome", "role": role})
            return
        if conn.view is None:
            conn.send({"op": "error", "code": "hello_first"})
            return
        try:
            if op == "sub":
                pattern = str(msg.get("pattern", ""))
                conn.view.subscribe(pattern, lambda t, p, c=conn: c.send({"op": "msg", "topic": t, "payload": p}))
            elif op == "pub":
                payload = msg.get("payload") or {}
                if not isinstance(payload, dict):
                    raise BusDenied("payload")
                conn.view.publish(str(msg.get("topic", "")), payload)
            else:
                conn.send({"op": "error", "code": "bad_op"})
        except BusDenied:
            conn.send({"op": "error", "code": f"{op}_denied",
                       "topic": str(msg.get("topic", msg.get("pattern", "")))[:64]})

    def stop(self) -> None:
        self._stop.set()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
        with self._lock:
            conns = list(self._conns)
        for c in conns:
            self._drop(c)
        if os.path.exists(self.path):
            try:
                os.unlink(self.path)
            except OSError:
                pass


# ---------------------------------------------------------------------------
# 유닉스 소켓: 각 프로세스 쪽 (SocketBus)
# ---------------------------------------------------------------------------

class SocketBus(Bus):
    """허브의 소켓에 접속해 쓰는 창구. 허브가 다시 켜지면 스스로 다시 붙고 구독도 다시 겁니다."""

    def __init__(self, path: str, role: str, reconnect_sec: float = 1.0):
        self.path = path
        self.role = role
        self.reconnect_sec = reconnect_sec
        self._subs: list[tuple[str, Handler]] = []
        self._sock: Optional[socket.socket] = None
        self._wlock = threading.Lock()
        self._stop = threading.Event()
        self.connected = threading.Event()
        self.errors: list[dict] = []            # 허브가 거절한 것들 (권한 밖의 요청 등)
        threading.Thread(target=self._run, name=f"bus-{role}", daemon=True).start()

    def wait_connected(self, timeout: float = 5.0) -> bool:
        return self.connected.wait(timeout)

    def _send(self, obj: dict) -> bool:
        data = (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
        with self._wlock:
            if self._sock is None:
                return False
            try:
                self._sock.sendall(data)
                return True
            except OSError:
                return False

    def publish(self, topic: str, payload: Optional[dict] = None) -> bool:
        return self._send({"op": "pub", "topic": topic, "payload": payload or {}})

    def subscribe(self, pattern: str, handler: Handler) -> None:
        self._subs.append((pattern, handler))
        if self.connected.is_set():
            self._send({"op": "sub", "pattern": pattern})

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                s.connect(self.path)
            except OSError:
                time.sleep(self.reconnect_sec)
                continue
            with self._wlock:
                self._sock = s
            self._send({"op": "hello", "role": self.role})
            buf = b""
            try:
                while not self._stop.is_set():
                    chunk = s.recv(4096)
                    if not chunk:
                        break
                    buf += chunk
                    while b"\n" in buf:
                        line, buf = buf.split(b"\n", 1)
                        self._on_line(line)
            except OSError:
                pass
            self.connected.clear()
            with self._wlock:
                self._sock = None
            try:
                s.close()
            except OSError:
                pass
            if not self._stop.is_set():
                time.sleep(self.reconnect_sec)

    def _on_line(self, line: bytes) -> None:
        try:
            msg = json.loads(line.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return
        op = msg.get("op")
        if op == "welcome":
            for pattern, _ in list(self._subs):
                self._send({"op": "sub", "pattern": pattern})
            self.connected.set()
        elif op == "msg":
            topic, payload = msg.get("topic", ""), msg.get("payload") or {}
            for pattern, handler in list(self._subs):
                if topic_matches(pattern, topic):
                    try:
                        handler(topic, dict(payload))
                    except Exception:
                        log.exception("handler failed for %s", topic)
        elif op == "error":
            self.errors.append(msg)
            del self.errors[:-50]

    def close(self) -> None:
        self._stop.set()
        with self._wlock:
            if self._sock is not None:
                try:
                    self._sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
