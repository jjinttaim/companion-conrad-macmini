#!/usr/bin/env bash
# CompAnIon 맥 앱(.app)과 설치 디스크 이미지(.dmg)를 만듭니다.
#
#   맥에서:     bash build.sh            (clang, codesign, hdiutil 사용. 압축된 UDZO dmg)
#   리눅스에서: bash build.sh            (zig, rcodesign, xorriso 사용. ISO/HFS+ 겹친 dmg)
#
# 리눅스에 필요한 것
#   zig        pip install ziglang       (또는 ZIG=/path/to/zig)
#   rcodesign  apple-codesign 0.29 이상  (또는 RCODESIGN=/path/to/rcodesign)
#   xorriso    apt install xorriso
#   Pillow     아이콘 그리기 (python3 -m pip install pillow)
#
# 서명: 애플 개발자 인증서 없이 "ad-hoc" 서명만 합니다. 그래서 처음 열 때 macOS 가 한 번 막고,
# 시스템 설정 > 개인정보 보호 및 보안 > "그래도 열기" 로 엽니다 (README.md).
# 결과: dist/CompAnIon.app, dist/CompAnIon.dmg, dist/CompAnIon-mac.zip, dist/SHA256SUMS
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
VERSION="${VERSION:-1.0.0}"
BUILD="${BUILD:-1}"
OUT="$HERE/dist"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
APP="$OUT/CompAnIon.app"
PY="${PYTHON:-python3}"

echo "== CompAnIon for Mac $VERSION ($BUILD)"
rm -rf "$OUT"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

# 1. 실행 파일 (Apple 실리콘 + 인텔 한 파일)
if [ "$(uname -s)" = "Darwin" ]; then
  clang -O2 -Wall -Wextra -arch arm64 -arch x86_64 -mmacosx-version-min=11.0 \
    -DAPP_VERSION="\"$VERSION\"" -o "$APP/Contents/MacOS/CompAnIon" "$HERE/src/main.c"
else
  ZIG="${ZIG:-$PY -m ziglang}"
  for arch in aarch64 x86_64; do
    $ZIG cc -target "$arch-macos.11.0" -O2 -Wall -Wextra -DAPP_VERSION="\"$VERSION\"" \
      -o "$WORK/CompAnIon-$arch" "$HERE/src/main.c"
  done
  "$PY" "$HERE/tools/fatmacho.py" "$APP/Contents/MacOS/CompAnIon" "$WORK/CompAnIon-aarch64" "$WORK/CompAnIon-x86_64"
fi
chmod 755 "$APP/Contents/MacOS/CompAnIon"

# 2. 묶음 안의 파일
sed -e "s/@VERSION@/$VERSION/" -e "s/@BUILD@/$BUILD/" "$HERE/resources/Info.plist.in" > "$APP/Contents/Info.plist"
printf 'APPL????' > "$APP/Contents/PkgInfo"
cp "$HERE/resources/connect.html" "$APP/Contents/Resources/connect.html"
"$PY" "$HERE/tools/make_icon.py" "$WORK/icon" > /dev/null
cp "$WORK/icon/AppIcon.icns" "$APP/Contents/Resources/AppIcon.icns"
find "$APP" -type d -exec chmod 755 {} +
find "$APP" -type f ! -path "*/MacOS/*" -exec chmod 644 {} +

# 3. ad-hoc 서명 (묶음 전체를 봉인해야 "손상됨" 대신 "확인할 수 없음" 경고가 나오고 그래도 열기가 됩니다)
if [ "$(uname -s)" = "Darwin" ]; then
  codesign --force --deep --sign - "$APP"
  codesign --verify --deep --strict "$APP"
elif [ "${SKIP_SIGN:-0}" != "1" ]; then
  RCODESIGN="${RCODESIGN:-rcodesign}"
  "$RCODESIGN" sign "$APP" > "$WORK/sign.log" 2>&1 || { cat "$WORK/sign.log"; exit 1; }
  echo "signed (ad-hoc): $APP"
fi

# 4. 디스크 이미지: 앱 + 응용 프로그램 폴더 바로 가기 + 처음 여는 법
STAGE="$WORK/stage"
mkdir -p "$STAGE"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
cp "$HERE/resources/FIRST_OPEN.txt" "$STAGE/First open - 처음 여는 법.txt"
if [ "$(uname -s)" = "Darwin" ]; then
  hdiutil create -volname CompAnIon -srcfolder "$STAGE" -ov -format UDZO "$OUT/CompAnIon.dmg" > /dev/null
else
  xorriso -as mkisofs -quiet -V CompAnIon -R -hfsplus -apm-block-size 2048 \
    -o "$OUT/CompAnIon.dmg" "$STAGE"
  "$PY" "$HERE/tools/check_dmg.py" "$OUT/CompAnIon.dmg" CompAnIon
fi

# 5. dmg 가 안 열릴 때를 위한 zip (권한을 지킨 채로 묶음)
"$PY" - "$OUT" <<'PYEOF'
import os, sys, zipfile
out = sys.argv[1]
root = os.path.join(out, "CompAnIon.app")
with zipfile.ZipFile(os.path.join(out, "CompAnIon-mac.zip"), "w", zipfile.ZIP_DEFLATED) as z:
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(dirnames) + sorted(filenames):
            full = os.path.join(dirpath, name)
            arc = os.path.relpath(full, out) + ("/" if os.path.isdir(full) else "")
            info = zipfile.ZipInfo(arc, date_time=(2026, 12, 11, 0, 0, 0))
            mode = os.stat(full).st_mode
            info.external_attr = (mode & 0xFFFF) << 16 | (0x10 if os.path.isdir(full) else 0)
            info.create_system = 3
            if os.path.isdir(full):
                z.writestr(info, b"")
            else:
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, open(full, "rb").read())
PYEOF

(cd "$OUT" && sha256sum CompAnIon.dmg CompAnIon-mac.zip CompAnIon.app/Contents/MacOS/CompAnIon > SHA256SUMS 2>/dev/null || shasum -a 256 CompAnIon.dmg CompAnIon-mac.zip CompAnIon.app/Contents/MacOS/CompAnIon > SHA256SUMS)
ls -la "$OUT"
echo "== done"
