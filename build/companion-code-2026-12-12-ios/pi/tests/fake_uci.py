#!/usr/bin/env python3
"""시험용 가짜 uci (OpenWrt 의 설정 명령). 진짜 uci 가 아닙니다.

deploy/router/router_side.sh 를 공유기 없이 돌려 보려고, 그 스크립트가 쓰는 만큼만 흉내 냅니다:
    uci [-q] get|set|delete|show|commit|batch
상태는 FAKE_UCI_STATE 가 가리키는 JSON 파일에 둡니다:
    {"network": [{".name": "lan", ".type": "interface", "ipaddr": "192.168.8.1"}, ...], "__commits": ["network", ...]}

이 가짜로 확인할 수 있는 것은 스크립트의 흐름과 따옴표 처리, 그리고 어떤 이름에 어떤 값을 쓰는지입니다.
진짜 uci 와 netifd, 방화벽이 그 값을 어떻게 받아들이는지는 실제 공유기에서 봐야 합니다.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys

STATE = os.environ.get("FAKE_UCI_STATE", "")


def load() -> dict:
    with open(STATE, "r", encoding="utf-8") as f:
        return json.load(f)


def save(state: dict) -> None:
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=1)


def find(state: dict, config: str, section: str):
    sections = state.get(config)
    if sections is None:
        return None
    m = re.fullmatch(r"@([A-Za-z0-9_-]+)\[(-?\d+)\]", section)
    if m:
        same = [s for s in sections if s[".type"] == m.group(1)]
        try:
            return same[int(m.group(2))]
        except IndexError:
            return None
    for s in sections:
        if s.get(".name") == section:
            return s
    return None


def shown_name(sections: list, s: dict) -> str:
    if s.get(".name"):
        return s[".name"]
    same = [x for x in sections if x[".type"] == s[".type"]]
    return f"@{s['.type']}[{same.index(s)}]"


def do(state: dict, argv: list[str], quiet: bool, out) -> int:
    if not argv:
        return 1
    cmd, rest = argv[0], argv[1:]
    if cmd == "commit":
        state.setdefault("__commits", []).append(rest[0] if rest else "*")
        return 0
    if cmd == "show":
        for config in ([rest[0]] if rest else sorted(k for k in state if not k.startswith("__"))):
            if config not in state:
                return 1
            for s in state[config]:
                name = shown_name(state[config], s)
                out(f"{config}.{name}={s['.type']}")
                for k, v in s.items():
                    if not k.startswith("."):
                        out(f"{config}.{name}.{k}='{v}'")
        return 0
    if not rest:
        return 1
    target, _, value = rest[0].partition("=")
    parts = target.split(".", 2)
    if len(parts) < 2:
        return 1
    config, section = parts[0], parts[1]
    option = parts[2] if len(parts) > 2 else None
    found = find(state, config, section)
    if cmd == "get":
        if found is None or (option is not None and option not in found):
            if not quiet:
                print("uci: Entry not found", file=sys.stderr)
            return 1
        out(found[".type"] if option is None else str(found[option]))
        return 0
    if cmd == "set":
        if "=" not in rest[0]:
            return 1
        if option is None:
            if found is None:
                if section.startswith("@"):
                    return 1
                state.setdefault(config, []).append({".name": section, ".type": value})
            else:
                found[".type"] = value
            return 0
        if found is None:
            if not quiet:
                print("uci: Invalid argument", file=sys.stderr)
            return 1
        found[option] = value
        return 0
    if cmd == "delete":
        if found is None:
            return 1
        if option is None:
            state[config].remove(found)
        elif option in found:
            del found[option]
        else:
            return 1
        return 0
    return 1


def main(argv: list[str]) -> int:
    quiet = False
    while argv and argv[0].startswith("-"):
        if argv[0] == "-q":
            quiet = True
        argv = argv[1:]
    state = load()
    lines: list[str] = []
    if argv and argv[0] == "batch":
        code = 0
        for raw in sys.stdin.read().splitlines():
            words = shlex.split(raw)
            if words and do(state, words, quiet, lines.append) != 0:
                code = 1
    else:
        code = do(state, argv, quiet, lines.append)
    save(state)
    if lines:
        print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
