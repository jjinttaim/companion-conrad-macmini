#!/usr/bin/env python3
"""IoT 공유기에 그 역할의 열쇠로 붙어 보고, 읽히는지와 그 열쇠가 읽기 명령 하나에만 묶여 있는지 알려 주는 확인 도구 (맥미니판).

    sudo -u _companion_audit ../venv/bin/python tools/router_probe.py --config /etc/companion/config.yaml --as audit
    sudo -u _companion_exec ../venv/bin/python tools/router_probe.py --config /etc/companion/config.yaml --as exec

이름=값 줄들을 내고, 읽혔으면 0 으로, 아니면 3 으로 끝납니다.

    read=ok 또는 failed        감사: 통신 기록과 주소 표 / 행정: 주소 표
    why=...                    안 읽혔을 때의 까닭
    connections=N              (감사) 공유기가 보낸 연결 기록의 줄 수
    neighbours=N               주소와 MAC 이 같이 적힌 기기 수
    forced=yes, no, unknown    다른 명령(echo)을 보내 봅니다. 그래도 읽기 명령의 답만 오면 yes (열쇠가 그 명령에 묶여 있음)
    channel=6, isolate=1 ...   (감사) 공유기가 알려 준 상태 줄들 (deploy/router/companion-stats 의 state 칸)

설치 확인(deploy/macos/check_install_mac.sh)이 씁니다. 프로그램이 쓰는 것과 똑같은 ssh 명령(audit/router.py)으로
붙으므로, 여기서 읽히면 그 역할의 프로세스도 같은 열쇠와 같은 설정으로 읽을 수 있습니다. 아무것도 바꾸지 않습니다.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from companion.audit.collect import CollectError, parse_ip_neigh  # noqa: E402
from companion.audit.router import MARK, RouterSource, ssh_command  # noqa: E402
from companion.config import load_config  # noqa: E402

SHELL_TEST = "companion-shell-test"
# 공유기가 보낸 상태 줄 가운데 이 모양인 것만 그대로 내보냅니다 (터미널에 찍히는 글이라 다른 것은 버립니다)
STATE_LINE = re.compile(r"[a-z_]{1,24}=[A-Za-z0-9_.:-]{0,40}")


def forced(src: RouterSource, runner: Callable = subprocess.run) -> str:
    """그 열쇠로 다른 명령을 보내 봅니다. yes: 읽기 명령의 답만 왔다 / no: 보낸 명령이 돌았다 / unknown: 알 수 없음."""
    cmd = ssh_command(src.host, src.user, src.key, src.known_hosts, src.port, remote=f"echo {SHELL_TEST}")
    try:
        done = runner(cmd, capture_output=True, text=True, timeout=src.timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    out = done.stdout or ""
    if any(line.strip() == SHELL_TEST for line in out.splitlines()):
        return "no"
    if done.returncode == 0 and out.lstrip().startswith(f"{MARK}{src.header} "):
        return "yes"
    return "unknown"


def probe(cfg, role: str, runner: Callable = subprocess.run) -> tuple[int, list[str]]:
    if cfg.network.source != "router":
        return 3, ["read=failed", f"why=network.source is {cfg.network.source}, so nothing is read from a router"]
    src = RouterSource.from_config(cfg, runner) if role == "audit" else RouterSource.neigh_from_config(cfg, runner)
    try:
        parts = src.sections()
        need = ("conntrack", "neigh") if role == "audit" else ("neigh",)
        missing = [name for name in need if name not in parts]
        if missing:
            raise CollectError(f"the router's answer has no {' and no '.join(missing)} part")
    except CollectError as e:
        return 3, ["read=failed", "why=" + " ".join(str(e).split())]
    lines = ["read=ok"]
    if role == "audit":
        lines.append(f"connections={sum(1 for ln in parts['conntrack'].splitlines() if ln.strip())}")
    lines.append(f"neighbours={len(parse_ip_neigh(parts['neigh']))}")
    lines.append("forced=" + forced(src, runner))
    for line in parts.get("state", "").splitlines():
        if STATE_LINE.fullmatch(line.strip()):
            lines.append(line.strip())
    return 0, lines


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="check what this user's router key can read")
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--as", dest="role", required=True, choices=("audit", "exec"),
                    help="audit: traffic records and address table. exec: address table only")
    a = ap.parse_args(argv)
    code, lines = probe(load_config(a.config), a.role)
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
