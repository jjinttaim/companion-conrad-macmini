"""앱 아이콘(AppIcon.icns)을 만듭니다. 홀로그램 캐릭터 얼굴과 같은 모양입니다.

검정 둥근 사각형 위에 회색 얼굴, 왼눈은 행정 초록, 오른눈은 감사 보라, 입은 사법의 흰 버튼.
macOS 11 이후 아이콘 격자(1024 칸에 824 판, 모서리 반지름 약 185)를 따릅니다.
빛 번짐과 그라데이션은 쓰지 않습니다 (디자인 시스템).

사용: python3 make_icon.py <나갈 폴더>   → AppIcon.icns, AppIcon-1024.png
"""
import os
import sys

from PIL import Image, ImageDraw

EXEC, AUDIT, JUDGE, FACE, BG, EDGE = "#2cff05", "#bf00ff", "#f2f2f2", "#2d2d2d", "#000000", "#4a4a4a"


def draw(size: int = 1024) -> Image.Image:
    k = 4                                        # 4배로 그려서 줄이면 가장자리가 매끈
    S = size * k
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    u = S / 1024
    plate = (100 * u, 100 * u, 924 * u, 924 * u)
    d.rounded_rectangle(plate, radius=185 * u, fill=BG, outline=EDGE, width=round(6 * u))
    # 얼굴: 64 칸 그림(4,6,56,44, r12)을 판 안에 맞춥니다
    s = 9.5 * u                                  # 64 칸 하나의 크기
    ox, oy = 512 * u - 32 * s, 520 * u - 32 * s
    R = lambda x, y, w, h: (ox + x * s, oy + y * s, ox + (x + w) * s, oy + (y + h) * s)
    d.rounded_rectangle(R(4, 6, 56, 44), radius=12 * s, fill=FACE)
    d.ellipse(R(18, 21, 10, 10), fill=EXEC)
    d.ellipse(R(36, 21, 10, 10), fill=AUDIT)
    d.rounded_rectangle(R(24, 36, 16, 5), radius=2.5 * s, fill=JUDGE)
    d.rounded_rectangle(R(26, 53, 12, 5), radius=2.5 * s, fill=FACE)
    return img.resize((size, size), Image.LANCZOS)


def main(out: str) -> None:
    os.makedirs(out, exist_ok=True)
    big = draw(1024)
    big.save(os.path.join(out, "AppIcon-1024.png"))
    big.save(os.path.join(out, "AppIcon.icns"), sizes=[(16, 16), (32, 32), (64, 64), (128, 128), (256, 256), (512, 512), (1024, 1024)])
    print("icon:", os.path.join(out, "AppIcon.icns"))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
