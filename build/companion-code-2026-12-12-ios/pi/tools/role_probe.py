#!/usr/bin/env python3
"""허브의 소켓에 "나는 이 역할이다"라고 말해 보고, 받아 주는지 알려 주는 작은 확인 도구.

    python tools/role_probe.py --config /etc/companion/config.yaml --role audit
    python tools/role_probe.py --config /etc/companion/config.yaml --role app --try-sub audit.window

출력과 종료 값:  accepted (0) / denied (3) / unreachable (4)
--try-sub 를 주면 역할을 받은 뒤 그 주제를 듣겠다고 해 보고, 허브가 받아 주면 accepted, 거절하면 denied 입니다.
듣기만 해 보는 것이라 아무 일도 일어나지 않습니다. 내기(pub)는 일부러 시험하지 않습니다: 거절돼야 할 것이
통과하면 그 순간 실제 명령이 나가 버리기 때문입니다 (내기 권한은 tests/test_bus.py 가 봅니다).

설치 확인(deploy/check_install.sh)이 씁니다. 행정 사용자로 "나는 감사다"라고 했을 때 denied 가 나와야
역할 분리가 실제로 걸려 있는 것입니다. 인사만 하고 바로 끊으며, 아무 메시지도 내지 않습니다.
"""

from __future__ import annotations

import argparse
import json
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from companion.config import load_config  # noqa: E402


def _read_line(s: socket.socket, buf: bytes) -> tuple[dict, bytes]:
    while b"\n" not in buf:
        chunk = s.recv(4096)
        if not chunk:
            raise ConnectionError("closed")
        buf += chunk
    line, rest = buf.split(b"\n", 1)
    return json.loads(line.decode("utf-8")), rest


def probe(path: str, role: str, timeout: float = 3.0, try_sub: str = "") -> str:
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(timeout)
        s.connect(path)
    except OSError:
        return "unreachable"
    try:
        s.sendall((json.dumps({"op": "hello", "role": role}) + "\n").encode("utf-8"))
        answer, rest = _read_line(s, b"")
        if not (answer.get("op") == "welcome" and answer.get("role") == role):
            return "denied"
        if not try_sub:
            return "accepted"
        # 허브는 받아 준 듣기에는 답하지 않고, 거절할 때만 오류를 보냅니다. 그래서 잠깐 기다려 오류가 없으면 받아 준 것
        s.sendall((json.dumps({"op": "sub", "pattern": try_sub}) + "\n").encode("utf-8"))
        s.settimeout(1.0)
        try:
            while True:
                answer, rest = _read_line(s, rest)
                if answer.get("op") == "error":
                    return "denied"
        except socket.timeout:
            return "accepted"
    except (OSError, ValueError):
        return "denied"
    finally:
        s.close()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="check whether the hub gives this user that role")
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--socket", help="give the socket path directly instead of a config")
    ap.add_argument("--role", required=True, choices=("exec", "audit", "screen", "app", "tool", "hub"))
    ap.add_argument("--try-sub", default="", help="after getting the role, ask to listen to this topic (nothing else happens)")
    a = ap.parse_args(argv)
    path = a.socket or load_config(a.config).bus.socket
    result = probe(path, a.role, try_sub=a.try_sub)
    print(result)
    return {"accepted": 0, "denied": 3, "unreachable": 4}[result]


if __name__ == "__main__":
    sys.exit(main())
