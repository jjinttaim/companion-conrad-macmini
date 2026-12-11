#!/usr/bin/env python3
"""Screen capture: make a PNG of the screen for each situation, without a board.

판사 칩 대역과 가짜 통신으로 상황(평소, 승인 대기, 주의, 차단)을 만든 뒤, 크롬을 창 없이 띄워
화면을 찍습니다. 디자인을 손볼 때, 그리고 발표 자료에 넣을 화면 그림이 필요할 때 씁니다.

    python tools/screen_shots.py --out shots            # 854x480
    python tools/screen_shots.py --out shots --size 800x480 --lang ko

크롬(또는 크로미움)이 있어야 합니다. 없으면 --chrome 으로 실행 파일 위치를 알려 주세요.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from companion.config import parse_config  # noqa: E402
from companion.runtime import Stack, VirtualClock  # noqa: E402

CLOUD = "52.10.20.30"        # 카메라 제조사 클라우드라고 치는 주소
STRANGER = "203.0.113.77"    # 처음 보는 바깥 주소 (문서용 주소 대역)


def demo_config(lang: str, base_dir: str):
    return parse_config({
        "devices": [
            {"name": "living", "kind": "camera", "mac": "02:00:00:00:00:01", "label": "Living room camera" if lang == "en" else "거실 카메라",
             "relay_channel": 0, "thresh_bps": 50000},
            {"name": "door", "kind": "camera", "mac": "02:00:00:00:00:03", "label": "Front door camera" if lang == "en" else "현관 카메라",
             "relay_channel": 2, "thresh_bps": 50000},
            {"name": "fakeplug", "kind": "fake_plug", "mac": "02:00:00:00:00:02", "label": "Test plug" if lang == "en" else "시험 플러그",
             "relay_channel": 1, "thresh_bps": 5000},
            {"name": "desk_lamp", "kind": "light", "label": "Desk lamp" if lang == "en" else "책상 조명",
             "ha_entity": "light.desk_lamp"},
        ],
        "judge": {"mode": "fake"},
        "home_assistant": {"enabled": False, "allow_entities": ["light.desk_lamp"]},
        "executive": {"provider": "scripted", "language": lang},
        "audit": {"llm": {"enabled": False}},
        "screen": {"language": lang},
    }, base_dir=base_dir)


def find_chrome(explicit: str = "") -> str:
    for name in (explicit, "google-chrome", "chromium", "chromium-browser", "chrome"):
        if name and (os.path.isfile(name) or shutil.which(name)):
            return name if os.path.isfile(name) else shutil.which(name)
    return ""


def shoot(chrome: str, url: str, path: str, width: int, height: int) -> bool:
    with tempfile.TemporaryDirectory() as profile:
        cmd = [chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
               "--force-device-scale-factor=1", f"--window-size={width},{height}",
               f"--user-data-dir={profile}", "--virtual-time-budget=3000", f"--screenshot={path}", url]
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=90, check=False)
    return done.returncode == 0 and os.path.exists(path)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default="shots")
    ap.add_argument("--size", default="854x480")
    ap.add_argument("--lang", default="en", choices=["en", "ko"])
    ap.add_argument("--chrome", default="")
    args = ap.parse_args()
    width, height = (int(x) for x in args.size.split("x"))
    chrome = find_chrome(args.chrome)
    if not chrome:
        print("Chrome not found. Give its location with --chrome.", file=sys.stderr)
        return 2
    os.makedirs(args.out, exist_ok=True)

    with tempfile.TemporaryDirectory() as work:
        cfg = demo_config(args.lang, work)
        stack = Stack(cfg, clock=VirtualClock())
        net = stack.traffic
        for cam in ("living", "door"):
            net.set_flow(cam, CLOUD, 5800, 2000)
        net.set_flow("fakeplug", CLOUD, 40, 30)
        stack.boot()
        port = stack.start_screen(port=0)
        base = f"http://127.0.0.1:{port}/?once=1"
        made: list[str] = []

        def snap(name: str, *views: str) -> None:
            for view in views:
                path = os.path.join(args.out, f"{name}_{view}.png")
                if shoot(chrome, f"{base}&view={view}", path, width, height):
                    made.append(path)
                else:
                    print(f"could not capture: {path}", file=sys.stderr)

        try:
            # 감사가 '평소'를 배우는 시간
            cfg.audit.learn_baseline = True
            stack.step(200)
            cfg.audit.learn_baseline = False
            stack.step(125)
            snap("1_calm", "home", "face", "powers", "details")

            stack.say("turn on the desk lamp" if args.lang == "en" else "책상 조명 켜 줘")
            stack.step(6)
            snap("2_reply", "home")

            stack.say("show me the front door camera" if args.lang == "en" else "현관 카메라 보여 줘")
            stack.step(3)
            snap("3_asking", "home", "face", "powers")
            stack.press_button()
            stack.step(3)
            snap("4_viewing", "home", "powers")
            stack.press_button(long=True)       # 승인 거두기
            stack.step(40)

            # 거실 카메라가 처음 보는 곳으로 많은 데이터를 보내기 시작한다
            net.set_flow("living", STRANGER, 400_000, 4000)
            stack.step(6)
            snap("5_blocked", "home", "face", "powers", "details")
            stack.step(40)
            snap("6_blocked_later", "home")
        finally:
            stack.stop()
    for path in made:
        print(path)
    return 0 if made else 1


if __name__ == "__main__":
    sys.exit(main())
