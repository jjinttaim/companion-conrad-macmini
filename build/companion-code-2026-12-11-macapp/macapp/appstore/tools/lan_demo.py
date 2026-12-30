"""CI 확인용: 데모 허브를 이 맥의 모든 주소(0.0.0.0)에 엽니다. 평소 데모는 127.0.0.1 에만 열립니다.
App Store 판이 같은 와이파이의 허브(평문 http, LAN 주소)에 붙는지 볼 때만 쓰고, 집에서는 쓰지 않습니다.

    cd pi && venv/bin/python ../macapp/appstore/tools/lan_demo.py demo --no-key --app-port 18092 --port 18093
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "..", "pi")))

import companion.demo as demo  # noqa: E402
from companion.__main__ import main  # noqa: E402

_plain = demo.demo_config


def _open(*a, **k):
    cfg = _plain(*a, **k)
    cfg.app.host = "0.0.0.0"
    return cfg


demo.demo_config = _open
raise SystemExit(main())
