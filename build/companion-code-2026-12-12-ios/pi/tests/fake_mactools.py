#!/usr/bin/env python3
"""시험용 가짜 맥 도구 몇 개 (id, chown, install 의 주인 적기, sudo -u 사용자 test, pgrep). 진짜 도구가 아닙니다.

tests/macstubs.py 가 PATH 앞에 두는 작은 스크립트들이 이것을 부릅니다.

    id 이름                 가짜 디렉터리 서비스(fake_dscl.py 의 상태)에 그 사용자가 있으면 0
    chown [-R] 주인 경로…    실제로 바꾸지 않고 STUB_DIR/owners.json 에 "누구 것으로 했는지"만 적습니다
    install-note …          install 의 -o, -g 와 목적지를 같은 파일에 적습니다 (실제 복사는 진짜 install 이 합니다)
    access 사용자 -r|-w|-x 경로
                            그 사용자가 그 경로를 읽거나 쓸 수 있는가. 적어 둔 주인과 그룹, 파일의 실제 권한 숫자,
                            윗폴더의 지나가기(x) 권한으로 따집니다. 설치 스크립트가 정한 권한이 설치 확인
                            스크립트가 기대하는 것과 맞는지 맥 없이 보려는 것입니다.
    pgrep -u 사용자 -f 무늬   STUB_DIR/running 의 줄("사용자 명령줄")에서 찾습니다

이것으로 알 수 없는 것: 진짜 macOS 가 그 권한을 어떻게 적용하는지 (ACL, 시스템 보호, launchd 가 여는 파일).
그것은 실제 맥에서 deploy/macos/check_install_mac.sh 로 봅니다.
"""

import json
import os
import re
import sys

STUB_DIR = os.environ.get("STUB_DIR", "")
OWNERS = os.path.join(STUB_DIR, "owners.json")
DEFAULT_OWNER = ("root", "wheel")       # 적어 두지 않은 파일: root 가 만든 것으로 칩니다


def load_owners() -> list:
    try:
        with open(OWNERS, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return []


def note_owner(records: list, path: str, user: str, group: str, recursive: bool = False) -> None:
    path = os.path.abspath(path)
    if not user or not group:           # 한쪽만 바꿀 때는 다른 쪽을 지금 값에서 가져옵니다
        old_user, old_group = owner_of(records, path)
        user, group = user or old_user, group or old_group
    records.append({"path": path, "user": user, "group": group, "recursive": recursive})


def owner_of(records: list, path: str) -> tuple:
    path = os.path.abspath(path)
    for rec in reversed(records):       # 나중에 적은 것이 이깁니다
        if rec["path"] == path or (rec["recursive"] and path.startswith(rec["path"] + os.sep)):
            return rec["user"], rec["group"]
    return DEFAULT_OWNER


def groups_of(user: str) -> set:
    """그 사용자가 든 그룹 이름들: 기본 그룹(가짜 디렉터리 서비스)과 dseditgroup 으로 넣은 그룹."""
    groups = set()
    try:
        with open(os.environ.get("FAKE_DSCL_STATE", ""), "r", encoding="utf-8") as f:
            state = json.load(f)
    except (FileNotFoundError, ValueError):
        state = {}
    gid = (state.get(f"/Users/{user}") or {}).get("PrimaryGroupID")
    for path, rec in state.items():
        if path.startswith("/Groups/") and isinstance(rec, dict) and rec.get("PrimaryGroupID") == gid:
            groups.add(path.rsplit("/", 1)[-1])
    try:
        with open(os.path.join(STUB_DIR, "members"), "r", encoding="utf-8") as f:
            for line in f:
                who, _, group = line.strip().partition(" ")
                if who == user and group:
                    groups.add(group)
    except FileNotFoundError:
        pass
    return groups


def allowed(user: str, kind: str, path: str) -> bool:
    """kind 는 r, w, x 가운데 하나. 가짜 폴더(STUB_DIR) 밖의 윗폴더는 지나갈 수 있다고 칩니다."""
    path = os.path.abspath(path)
    if not os.path.lexists(path):
        return False
    if user == "root":
        return True
    records, groups = load_owners(), groups_of(user)

    def bit(p: str, k: str) -> bool:
        owner, group = owner_of(records, p)
        shift = 6 if owner == user else 3 if group in groups else 0
        return bool((os.stat(p).st_mode >> shift) & {"r": 4, "w": 2, "x": 1}[k])

    parent = os.path.dirname(path)
    while parent.startswith(STUB_DIR + os.sep):
        if not bit(parent, "x"):
            return False
        parent = os.path.dirname(parent)
    return bit(path, kind)


def cmd_id(argv: list) -> int:
    try:
        with open(os.environ.get("FAKE_DSCL_STATE", ""), "r", encoding="utf-8") as f:
            return 0 if f"/Users/{argv[0]}" in json.load(f) else 1
    except (FileNotFoundError, ValueError, IndexError):
        return 1


def cmd_chown(argv: list) -> int:
    recursive = "-R" in argv
    rest = [a for a in argv if a != "-R"]
    if len(rest) < 2:
        return 1
    user, _, group = rest[0].partition(":")
    records = load_owners()
    for path in rest[1:]:
        note_owner(records, path, user, group, recursive)
    with open(OWNERS, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=1)
    return 0


def cmd_install_note(argv: list) -> int:
    """install 의 인자에서 -o, -g 와 목적지를 읽어 적습니다. 주인을 정하지 않은 install 은 적지 않습니다."""
    user = group = ""
    directory = False
    plain = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("-o", "-g", "-m"):
            if a == "-o":
                user = argv[i + 1]
            elif a == "-g":
                group = argv[i + 1]
            i += 2
            continue
        if a == "-d":
            directory = True
        elif not a.startswith("-"):
            plain.append(a)
        i += 1
    if not (user or group) or not plain:
        return 0
    records = load_owners()
    if directory:
        targets = plain
    else:
        dest = plain[-1]
        targets = [os.path.join(dest, os.path.basename(plain[0]))] if os.path.isdir(dest) else [dest]
    for path in targets:
        note_owner(records, path, user, group)
    with open(OWNERS, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=1)
    return 0


def cmd_access(argv: list) -> int:
    user, flag, path = argv[0], argv[1], argv[2]
    return 0 if allowed(user, flag.lstrip("-"), path) else 1


def cmd_pgrep(argv: list) -> int:
    user = pattern = ""
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "-u":
            user = argv[i + 1]
            i += 2
            continue
        if a not in ("-f", "--"):
            pattern = a
        i += 1
    found = 0
    try:
        with open(os.path.join(STUB_DIR, "running"), "r", encoding="utf-8") as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        lines = []
    for n, line in enumerate(lines):
        who, _, cmdline = line.partition(" ")
        if who == user and re.search(pattern, cmdline):
            print(4000 + n)
            found += 1
    return 0 if found else 1


COMMANDS = {"id": cmd_id, "chown": cmd_chown, "install-note": cmd_install_note, "access": cmd_access, "pgrep": cmd_pgrep}

if __name__ == "__main__":
    raise SystemExit(COMMANDS[sys.argv[1]](sys.argv[2:]))
