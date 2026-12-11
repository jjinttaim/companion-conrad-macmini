#!/usr/bin/env python3
"""시험용 가짜 dscl (맥의 사용자와 그룹 명령). 진짜 dscl 이 아닙니다.

deploy/macos/setup_mac.sh 를 맥 없이 돌려 보려고, 그 스크립트가 쓰는 만큼만 흉내 냅니다:
    dscl . -read 경로 [이름]        없는 기록이면 오류, 없는 이름이면 "No such key: 이름"
    dscl . -create 경로 [이름 값]
    dscl . -list /Users UniqueID   (또는 /Groups PrimaryGroupID)
    dscl . -delete 경로
상태는 FAKE_DSCL_STATE 가 가리키는 JSON 파일에 둡니다: {"/Users/root": {"UniqueID": "0"}, ...}
부른 명령은 그 파일의 "__calls" 에 차례로 적습니다.

이 가짜로 확인할 수 있는 것은 스크립트의 흐름(이미 있으면 건너뛰는지, 쓰는 번호를 피하는지, 만들다 만 계정을
고치는지)입니다. 진짜 맥의 디렉터리 서비스가 그 값을 어떻게 받아들이는지는 실제 맥에서 봐야 합니다.
"""

from __future__ import annotations

import json
import os
import sys

STATE = os.environ.get("FAKE_DSCL_STATE", "")


def main(argv: list[str]) -> int:
    with open(STATE, "r", encoding="utf-8") as f:
        state = json.load(f)
    state.setdefault("__calls", []).append(" ".join(argv))
    code = run(state, argv)
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=1)
    return code


def run(state: dict, argv: list[str]) -> int:
    if len(argv) < 3 or argv[0] != ".":
        print("usage: dscl . -read|-create|-list|-delete path [key [value]]", file=sys.stderr)
        return 1
    verb, path, rest = argv[1], argv[2], argv[3:]
    if verb == "-read":
        record = state.get(path)
        if record is None:
            print("<dscl_cmd> DS Error: -14136 (eDSRecordNotFound)", file=sys.stderr)
            return 56
        keys = rest or sorted(record)
        for key in keys:
            if key not in record:
                print(f"No such key: {key}")
                continue
            value = record[key]
            print(f"{key}:\n {value}" if " " in value else f"{key}: {value}")       # 빈칸이 있는 값은 다음 줄에 찍힙니다
        return 0
    if verb == "-create":
        record = state.setdefault(path, {})
        if len(rest) >= 2:
            record[rest[0]] = rest[1]
        return 0
    if verb == "-list":
        key = rest[0] if rest else None
        for name in sorted(k for k in state if k.startswith(path + "/")):
            short = name[len(path) + 1:]
            if key is None:
                print(short)
            elif key in state[name]:
                print(f"{short:<24}{state[name][key]}")
        return 0
    if verb == "-delete":
        if path not in state:
            print("<dscl_cmd> DS Error: -14136 (eDSRecordNotFound)", file=sys.stderr)
            return 56
        del state[path]
        return 0
    print(f"fake dscl: unsupported verb {verb}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
