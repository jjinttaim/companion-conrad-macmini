#!/usr/bin/env python3
"""Arduino 스케치 폴더에 판사 핵심 로직과 설정의 복사본을 넣습니다.

Arduino IDE 는 스케치 폴더 안의 파일만 컴파일하므로, judge_core/ 와 judge_config/ 의
파일을 judge_sniffer_v3/ 로 복사해 둡니다. 원본을 고친 뒤 이 스크립트를 한 번 돌리세요.

    python3 firmware/tools/sync_core.py          # 복사
    python3 firmware/tools/sync_core.py --check  # 복사본이 원본과 같은지만 확인
"""
import shutil
import sys
from pathlib import Path

FW = Path(__file__).resolve().parents[1]
SKETCH = FW / "judge_sniffer_v3"
FILES = [
    FW / "judge_core" / "judge_core.h",
    FW / "judge_core" / "judge_core.c",
    FW / "judge_core" / "jc_sha256.h",
    FW / "judge_core" / "jc_sha256.c",
    FW / "judge_config" / "judge_config.h",
]


def main() -> int:
    check = "--check" in sys.argv
    stale = []
    for src in FILES:
        dst = SKETCH / src.name
        same = dst.exists() and dst.read_bytes() == src.read_bytes()
        if check:
            if not same:
                stale.append(src.name)
        elif not same:
            shutil.copyfile(src, dst)
            print(f"copy: {src.relative_to(FW)} -> {dst.relative_to(FW)}")
    if check and stale:
        print("Copies differ from the originals:", ", ".join(stale))
        print("Run python3 firmware/tools/sync_core.py.")
        return 1
    print("The copies in the sketch folders match the originals." if check else "Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
