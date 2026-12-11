#!/usr/bin/env python3
"""config.example.yaml 을 라즈베리파이 설치용 설정으로 바꿉니다 (setup_pi.sh 가 부릅니다).

    python3 deploy/make_pi_config.py pi/config.example.yaml /etc/companion/config.yaml --operator pi

바꾸는 것은 다섯 줄뿐입니다. 기기 목록, 채널 같은 나머지는 팀이 직접 고칩니다.

    bus.socket             /run/companion/bus.sock          (허브 서비스가 만드는 폴더)
    bus.users              역할마다 다른 리눅스 사용자       (한 프로세스가 다른 역할 행세를 못 하게)
    data_dir               /var/lib/companion/hub           (허브만 쓸 수 있는 폴더: 사건 기록, 판사 칩 공개키)
    audit.model_path       /var/lib/companion/audit/...     (감사만 쓸 수 있는 폴더: 모델, 평소 기준)
    network.baseline_path  /var/lib/companion/audit/...

폴더를 나누는 이유: 행정 프로세스가 뚫려도 감사의 모델과 기준, 허브의 사건 기록을 고치지 못하게 하려는 것입니다.
주석을 지우지 않으려고 YAML 로 읽어 다시 쓰지 않고, 정확히 그 줄만 찾아 바꿉니다. 줄을 못 찾으면 멈춥니다.
"""

from __future__ import annotations

import argparse
import re
import sys

STATE = "/var/lib/companion"
SOCKET = "/run/companion/bus.sock"
USERS = {"exec": "companion-exec", "audit": "companion-audit", "screen": "companion-screen"}


def _users_line(operator: str) -> str:
    pairs = [f"{role}: {user}" for role, user in USERS.items()]
    if operator:
        pairs.append(f"tool: {operator}")
    return "  users: {" + ", ".join(pairs) + "}"


def convert(text: str, operator: str = "") -> str:
    """예시 설정의 글자를 설치용으로 바꿔 돌려줍니다. 바꿀 줄을 정확히 한 번씩 찾지 못하면 ValueError."""
    if operator and not re.fullmatch(r"[a-z_][a-z0-9_-]{0,31}", operator):
        raise ValueError(f"not a Linux user name: {operator!r}")
    edits = [
        (r"^  socket: /tmp/companion/bus\.sock\s*$", f"  socket: {SOCKET}"),
        (r"^  users: \{\}\s*$", _users_line(operator)),
        (r"^data_dir: data(\s+#.*)?$", f"data_dir: {STATE}/hub"),
        (r"^  model_path: models/number_auditor\.npz(\s+#.*)?$", f"  model_path: {STATE}/audit/number_auditor.npz"),
        (r"^  baseline_path: data/baseline\.json\s*$", f"  baseline_path: {STATE}/audit/baseline.json"),
    ]
    for pattern, replacement in edits:
        text, n = re.subn(pattern, replacement, text, flags=re.M)
        if n != 1:
            raise ValueError(f"the line to replace was found {n} times (must be once): {pattern}\n"
                             "If config.example.yaml has changed, update the table in this file as well.")
    return text


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="turn the example config into one for a Raspberry Pi install")
    ap.add_argument("src", help="pi/config.example.yaml")
    ap.add_argument("dst", help="where to write (e.g. /etc/companion/config.yaml). - prints to the screen")
    ap.add_argument("--operator", default="", help="Linux user name of the person who will use say, monitor and the experiment runner")
    args = ap.parse_args(argv)
    with open(args.src, "r", encoding="utf-8") as f:
        text = f.read()
    try:
        out = convert(text, args.operator)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    if args.dst == "-":
        sys.stdout.write(out)
    else:
        with open(args.dst, "x", encoding="utf-8") as f:      # 이미 있으면 덮어쓰지 않고 멈춘다
            f.write(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
