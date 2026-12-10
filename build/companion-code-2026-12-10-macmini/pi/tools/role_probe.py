#!/usr/bin/env python3
"""허브의 소켓에 "나는 이 역할이다"라고 말해 보고, 받아 주는지 알려 주는 작은 확인 도구.

    python tools/role_probe.py --config /etc/companion/config.yaml --role audit

출력과 종료 값:  accepted (0) / denied (3) / unreachable (4)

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


def probe(path: str, role: str, timeout: float = 3.0) -> str:
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(timeout)
        s.connect(path)
    except OSError:
        return "unreachable"
    try:
        s.sendall((json.dumps({"op": "hello", "role": role}) + "\n").encode("utf-8"))
        buf = b""
        while b"\n" not in buf:
            chunk = s.recv(4096)
            if not chunk:
                return "denied"
            buf += chunk
        answer = json.loads(buf.split(b"\n", 1)[0].decode("utf-8"))
        return "accepted" if answer.get("op") == "welcome" and answer.get("role") == role else "denied"
    except (OSError, ValueError):
        return "denied"
    finally:
        s.close()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="check whether the hub gives this user that role")
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--socket", help="give the socket path directly instead of a config")
    ap.add_argument("--role", required=True, choices=("exec", "audit", "screen", "tool", "hub"))
    a = ap.parse_args(argv)
    path = a.socket or load_config(a.config).bus.socket
    result = probe(path, a.role)
    print(result)
    return {"accepted": 0, "denied": 3, "unreachable": 4}[result]


if __name__ == "__main__":
    sys.exit(main())
