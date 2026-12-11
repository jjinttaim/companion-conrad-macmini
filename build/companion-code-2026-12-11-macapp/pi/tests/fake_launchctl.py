#!/usr/bin/env python3
"""시험용 가짜 launchctl (맥의 서비스 관리 명령). 진짜 launchctl 이 아닙니다.

deploy/macos 의 스크립트들(companionctl.sh, audit_experiment_mac.sh, setup_mac.sh --uninstall)을 맥 없이 돌려 보려고,
그 스크립트들이 쓰는 만큼만 흉내 냅니다:
    launchctl print system/<이름표>          올라와 있으면 0 (path, state, pid 줄을 찍음), 아니면 113
    launchctl bootstrap system <plist>       plist 의 Label 로 올림. 이미 올라와 있으면 5
    launchctl bootout system/<이름표>        내림. 진짜처럼 "조금 뒤에" 사라집니다 (print 가 몇 번 더 성공)
    launchctl enable system/<이름표>
상태는 FAKE_LAUNCHCTL_STATE 가 가리키는 JSON 파일에 둡니다:
    {"loaded": {이름표: {"path": ..., "args": [...]}}, "linger": {이름표: 남은 횟수}, "calls": [...]}
환경 변수
    FAKE_LAUNCHCTL_BOOTOUT_RC   bootout 이 돌려줄 값 (진짜는 내려가면서도 36 을 내는 일이 있습니다)
    FAKE_LAUNCHCTL_REFUSE       이 글자가 들어간 plist 는 bootstrap 이 거절합니다
    FAKE_LAUNCHCTL_STUCK        이 이름표는 bootout 해도 내려가지 않습니다

이 가짜로 확인할 수 있는 것은 스크립트의 흐름(내리고, 사라질 때까지 기다리고, 올리는 차례)입니다.
진짜 launchd 가 작업 파일을 받아들이는지, 서비스가 실제로 뜨는지는 실제 맥에서 봐야 합니다.
"""

from __future__ import annotations

import json
import os
import plistlib
import sys

STATE = os.environ.get("FAKE_LAUNCHCTL_STATE", "")
LINGER = 2          # bootout 뒤에 print 가 이만큼 더 성공합니다


def main(argv: list[str]) -> int:
    try:
        with open(STATE, "r", encoding="utf-8") as f:
            state = json.load(f)
    except FileNotFoundError:
        state = {}
    state.setdefault("loaded", {})
    state.setdefault("linger", {})
    state.setdefault("calls", []).append(" ".join(argv))
    code = run(state, argv)
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=1)
    return code


def label_of(target: str) -> str:
    return target.split("/", 1)[1] if "/" in target else target


def run(state: dict, argv: list[str]) -> int:
    loaded, linger = state["loaded"], state["linger"]
    if len(argv) < 2:
        print("usage: launchctl print|bootstrap|bootout|enable ...", file=sys.stderr)
        return 64
    verb = argv[0]
    if verb == "print":
        label = label_of(argv[1])
        if label in loaded:
            job = loaded[label]
            print(f"system/{label} = {{")
            print(f"\tpath = {job['path']}")
            print("\ttype = LaunchDaemon")
            print("\tstate = running")
            print("\targuments = {")
            for a in job["args"]:
                print(f"\t\t{a}")
            print("\t}")
            print("\tpid = 4242")
            print("}")
            return 0
        if linger.get(label, 0) > 0:
            linger[label] -= 1
            print(f"system/{label} = {{\n\tstate = not running\n}}")
            return 0
        print(f'Bad request.\nCould not find service "{label}" in domain for system', file=sys.stderr)
        return 113
    if verb == "bootstrap":
        if len(argv) < 3 or argv[1] != "system":
            return 64
        path = argv[2]
        refuse = os.environ.get("FAKE_LAUNCHCTL_REFUSE", "")
        try:
            with open(path, "rb") as f:
                job = plistlib.load(f)
        except Exception:
            print("Bootstrap failed: 5: Input/output error", file=sys.stderr)
            return 5
        label = job.get("Label", "")
        if (refuse and refuse in path) or label in loaded or linger.get(label, 0) > 0:
            print("Bootstrap failed: 5: Input/output error", file=sys.stderr)
            return 5
        loaded[label] = {"path": path, "args": list(job.get("ProgramArguments", []))}
        return 0
    if verb == "bootout":
        label = label_of(argv[1])
        if label not in loaded:
            print("Boot-out failed: 3: No such process", file=sys.stderr)
            return 3
        if label == os.environ.get("FAKE_LAUNCHCTL_STUCK", ""):
            return 0
        del loaded[label]
        linger[label] = LINGER
        code = int(os.environ.get("FAKE_LAUNCHCTL_BOOTOUT_RC", "0"))
        if code:
            print(f"Boot-out failed: {code}: Operation now in progress", file=sys.stderr)
        return code
    if verb == "enable":
        return 0
    print(f"fake launchctl: unsupported verb {verb}", file=sys.stderr)
    return 64


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
