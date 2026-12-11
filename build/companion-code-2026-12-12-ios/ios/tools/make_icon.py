"""iPhone 앱 아이콘(1024 × 1024, 투명 없음)과 에셋 카탈로그를 만듭니다.

맥 앱 아이콘(macapp/tools/make_icon.py)과 같은 얼굴입니다. iOS 는 모서리를 스스로 둥글게 깎으므로
검정 바탕을 가장자리까지 채우고, 얼굴을 조금 더 크게 놓습니다. 빛 번짐과 그라데이션은 쓰지 않습니다.

사용: python3 ios/tools/make_icon.py
"""
import json
import os

from PIL import Image, ImageDraw

EXEC, AUDIT, JUDGE, FACE, BG = "#2cff05", "#bf00ff", "#f2f2f2", "#2d2d2d", "#000000"
HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "..", "CompAnIon", "Assets.xcassets")


def draw(size: int = 1024) -> Image.Image:
    k = 4
    S = size * k
    img = Image.new("RGB", (S, S), BG)
    d = ImageDraw.Draw(img)
    u = S / 1024
    s = 12.4 * u                                  # 64 칸 하나의 크기
    ox, oy = 512 * u - 32 * s, 522 * u - 32 * s
    R = lambda x, y, w, h: (ox + x * s, oy + y * s, ox + (x + w) * s, oy + (y + h) * s)
    d.rounded_rectangle(R(4, 6, 56, 44), radius=12 * s, fill=FACE)
    d.ellipse(R(18, 21, 10, 10), fill=EXEC)
    d.ellipse(R(36, 21, 10, 10), fill=AUDIT)
    d.rounded_rectangle(R(24, 36, 16, 5), radius=2.5 * s, fill=JUDGE)
    d.rounded_rectangle(R(26, 53, 12, 5), radius=2.5 * s, fill=FACE)
    return img.resize((size, size), Image.LANCZOS)


def write_json(path: str, obj: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f, indent=2)
        f.write("\n")


def color(r: float, g: float, b: float) -> dict:
    return {"colors": [{"idiom": "universal", "color": {"color-space": "srgb", "components": {
        "red": f"{r:.3f}", "green": f"{g:.3f}", "blue": f"{b:.3f}", "alpha": "1.000"}}}],
        "info": {"author": "xcode", "version": 1}}


def main() -> None:
    info = {"info": {"author": "xcode", "version": 1}}
    write_json(os.path.join(ASSETS, "Contents.json"), info)
    icon_dir = os.path.join(ASSETS, "AppIcon.appiconset")
    os.makedirs(icon_dir, exist_ok=True)
    draw(1024).save(os.path.join(icon_dir, "AppIcon-1024.png"), optimize=True)
    write_json(os.path.join(icon_dir, "Contents.json"), {
        "images": [{"filename": "AppIcon-1024.png", "idiom": "universal", "platform": "ios", "size": "1024x1024"}],
        "info": {"author": "xcode", "version": 1}})
    write_json(os.path.join(ASSETS, "AccentColor.colorset", "Contents.json"), color(0x2C / 255, 1.0, 0x05 / 255))
    write_json(os.path.join(ASSETS, "LaunchBackground.colorset", "Contents.json"), color(0, 0, 0))
    print("icon:", os.path.join(icon_dir, "AppIcon-1024.png"))


if __name__ == "__main__":
    main()
