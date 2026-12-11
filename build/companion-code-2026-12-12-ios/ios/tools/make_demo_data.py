"""iOS 앱의 데모 모드에 넣을 자료를 만듭니다 (보드도 맥미니도 없이 화면을 보여 주려고, 그리고 앱 심사용).

    cd pi && ../ios/tools/make_demo_data.py 를 venv 파이썬으로:  venv/bin/python ../ios/tools/make_demo_data.py

만드는 것 (ios/CompAnIon/Resources/Data/):
    lines.json        사건 코드를 사람 말로 바꾸는 표 (서버의 /api/lines 와 같은 것, messages.py)
    demo_stats.json   그래프용 숫자 네 범위 (1h, 24h, 7d, 30d). appgate/simulate.py 가 흉내 낸 30일 기록에서
    demo_devices.json 데모 집의 기기 (이름, 종류, 릴레이 여부, 차단 선)

숫자는 실험 결과가 아니라 흉내입니다. 앱은 데모 모드에서 화면 위에 SIMULATION 이라고 찍습니다.
시각은 '지금'에서 몇 초 전인지로 바꿔 저장합니다. 앱이 열린 시각에 맞춰 다시 붙입니다.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PI = os.path.normpath(os.path.join(HERE, "..", "..", "pi"))
sys.path.insert(0, PI)

from companion.appgate.recorder import device_rows  # noqa: E402
from companion.appgate.server import lines_table  # noqa: E402
from companion.appgate.simulate import simulated_store  # noqa: E402
from companion.demo import demo_config  # noqa: E402

NOW = 1_800_000_000.0          # 고정 시각 (같은 씨앗이면 같은 자료)
OUT = os.path.normpath(os.path.join(HERE, "..", "CompAnIon", "Resources", "Data"))


def relative(stats: dict) -> dict:
    """절대 시각을 NOW 기준 상대 초로 (t, start, end, now, cuts[].ts)."""
    s = dict(stats)
    s["t"] = [round(t - NOW, 3) for t in s["t"]]
    for k in ("start", "end", "now"):
        s[k] = round(s[k] - NOW, 3)
    s["cuts"] = [dict(c, ts=round(c["ts"] - NOW, 3)) for c in s.get("cuts", [])]
    return s


def main() -> int:
    os.makedirs(OUT, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        cfg = demo_config(tmp)
        store = simulated_store(cfg, days=30, now=lambda: NOW)
        stats = {rng: relative(store.stats(rng, "")) for rng in ("1h", "24h", "7d", "30d")}
        devices = device_rows(cfg)
    with open(os.path.join(OUT, "demo_stats.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(OUT, "demo_devices.json"), "w", encoding="utf-8") as f:
        json.dump(devices, f, ensure_ascii=False, indent=1)
    with open(os.path.join(OUT, "lines.json"), "w", encoding="utf-8") as f:
        json.dump(lines_table(), f, ensure_ascii=False, indent=1, sort_keys=True)
    for name in ("demo_stats.json", "demo_devices.json", "lines.json"):
        print(name, os.path.getsize(os.path.join(OUT, name)), "bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
