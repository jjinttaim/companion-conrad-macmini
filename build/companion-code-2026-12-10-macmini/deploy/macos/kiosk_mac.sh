#!/bin/bash
# 화면(홀로그램 얼굴)을 전체 화면 브라우저로 띄웁니다 (맥미니판). 로그인하면 LaunchAgent 가 자동으로 실행합니다.
#   설치: deploy/macos/README.md 의 "Screen autostart"
# 화면 서버(com.companion.screen)가 뜰 때까지 기다렸다가 엽니다. 주소는 같은 맥 안(127.0.0.1)뿐입니다.
# 크롬 계열 브라우저가 필요합니다 (사파리에는 명령줄로 켜는 전체 화면 모드가 없습니다).
# 나가기: Cmd+Q. 정상 종료하면 다시 뜨지 않고, 브라우저가 죽으면 30초 뒤에 launchd 가 다시 띄웁니다.
#
# 주의: Claude 가 작성했고 실제 맥에서는 아직 돌려 보지 못했습니다.
set -u
URL=${COMPANION_SCREEN_URL:-http://127.0.0.1:8080/}
PROFILE=${COMPANION_KIOSK_PROFILE:-$HOME/Library/Application Support/CompAnIon/kiosk-profile}

n=0
while [ "$n" -lt 60 ]; do
  if curl -fsS -o /dev/null --max-time 2 "$URL"; then break; fi
  n=$((n + 1))
  sleep 2
done

BROWSER=""
for candidate in "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
                 "/Applications/Chromium.app/Contents/MacOS/Chromium" \
                 "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge" \
                 "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser" \
                 "$HOME/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"; do
  if [ -x "$candidate" ]; then BROWSER=$candidate; break; fi
done
if [ -z "$BROWSER" ]; then
  echo "No Chrome-family browser found in /Applications (Google Chrome, Chromium, Microsoft Edge, Brave)." >&2
  echo "Opening the screen in the default browser instead (not full screen)." >&2
  open "$URL"
  exit 0
fi

mkdir -p "$PROFILE"
# --user-data-dir: 따로 둔 프로필. 평소 쓰는 크롬이 켜져 있어도 이 창은 따로 뜨고 --kiosk 가 무시되지 않습니다.
# caffeinate -d -i: 이 브라우저가 떠 있는 동안 화면과 맥이 잠들지 않게 합니다.
exec caffeinate -d -i "$BROWSER" --kiosk --user-data-dir="$PROFILE" --no-first-run --no-default-browser-check \
  --noerrdialogs --disable-infobars --disable-session-crashed-bubble --disable-features=Translate \
  --overscroll-history-navigation=0 --check-for-update-interval=31536000 "$URL"
