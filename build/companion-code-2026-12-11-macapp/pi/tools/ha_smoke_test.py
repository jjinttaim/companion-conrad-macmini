#!/usr/bin/env python3
"""진짜 Home Assistant 에 붙여 보는 짧은 확인.

    export HA_TOKEN=...   # Home Assistant 장기 접근 토큰
    python tools/ha_smoke_test.py --url http://127.0.0.1:8123 --light light.desk_lamp --switch switch.desk_plug

하는 일: 상태 읽기, 조명 켜기(밝기 40%), 끄기, 플러그 켜고 끄기, 그리고 허용 목록에 없는
엔티티(카메라, 잠금장치)가 요청을 보내기 전에 거절되는지 확인. 끝나면 조명과 플러그를 원래대로 돌려놓습니다.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from companion.executive.home import HARestHome, HomeError  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8123")
    ap.add_argument("--token-env", default="HA_TOKEN")
    ap.add_argument("--light", required=True)
    ap.add_argument("--switch", required=True)
    ap.add_argument("--forbidden", nargs="*", default=["camera.demo_camera", "lock.front_door"],
                    help="entity to leave off the allow-list (to check that it is refused)")
    a = ap.parse_args()
    token = os.environ.get(a.token_env, "")
    if not token:
        print(f"No token in the environment variable {a.token_env}")
        return 2
    home = HARestHome(a.url, token, [a.light, a.switch])
    ok = True

    def check(name: str, cond: bool, detail: str = "") -> None:
        nonlocal ok
        ok = ok and cond
        print(f"  {'PASS' if cond else 'FAIL'}  {name}{('  ' + detail) if detail else ''}")

    check("ping", home.ping())
    before = home.states()
    check("states only show the allow-list", set(before) == {a.light, a.switch}, str(sorted(before)))

    home.turn_on(a.light, brightness_pct=40)
    time.sleep(1.0)
    s = home.states()[a.light]
    check("light on at 40%", s["state"] == "on" and s["brightness"] is not None and abs(s["brightness"] - 40) <= 2,
          str(s))
    home.turn_off(a.light)
    time.sleep(1.0)
    check("light off", home.states()[a.light]["state"] == "off")
    home.turn_on(a.switch)
    time.sleep(1.0)
    check("switch on", home.states()[a.switch]["state"] == "on")
    home.turn_off(a.switch)
    time.sleep(1.0)
    check("switch off", home.states()[a.switch]["state"] == "off")

    for ent in a.forbidden:
        for fn in (home.turn_on, home.turn_off):
            try:
                fn(ent)
                check(f"{ent} refused", False)
            except HomeError as e:
                check(f"{ent} refused ({fn.__name__})", e.code == "not_allowed")
    try:
        HARestHome(a.url, token, [a.light, "camera.demo_camera"])
        check("camera cannot be put on the allow-list", False)
    except HomeError:
        check("camera cannot be put on the allow-list", True)
    try:
        HARestHome(a.url, "wrong-token", [a.light]).states()
        check("wrong token is refused", False)
    except HomeError as e:
        check("wrong token is refused", e.code == "unauthorized")

    # 원래대로
    for ent in (a.light, a.switch):
        (home.turn_on if before[ent]["state"] == "on" else home.turn_off)(ent)
    print("ALL PASS" if ok else "SOME FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
