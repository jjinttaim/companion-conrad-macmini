"""데모 집이 쓰는 사건 문장 표(web/demo_lines.js)를 만듭니다. 서버의 /api/lines 와 같은 것 (companion/messages.py).

    cd pi && venv/bin/python ../macapp/appstore/tools/make_demo_lines.py [--check]

--check 는 파일을 고치지 않고, 지금 파일이 최신인지만 봅니다 (다르면 1 로 끝남).
"""
from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "..", "pi")))
OUT = os.path.normpath(os.path.join(HERE, "..", "web", "demo_lines.js"))

from companion.appgate.server import lines_table  # noqa: E402


def text() -> str:
    return ("/* tools/make_demo_lines.py 가 만든 파일. 손으로 고치지 마세요 (원본: pi/companion/messages.py). */\n"
            "window.__companionDemoLines = " + json.dumps(lines_table(), ensure_ascii=False, indent=1, sort_keys=True) + ";\n")


if __name__ == "__main__":
    new = text()
    if "--check" in sys.argv:
        old = open(OUT, encoding="utf-8").read() if os.path.exists(OUT) else ""
        print("demo_lines.js", "is up to date" if old == new else "is stale: run make_demo_lines.py")
        raise SystemExit(0 if old == new else 1)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(new)
    print("demo_lines.js", len(new.encode()), "bytes")
