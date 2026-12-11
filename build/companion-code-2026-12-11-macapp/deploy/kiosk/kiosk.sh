#!/usr/bin/env bash
# 화면(홀로그램 얼굴)을 전체 화면 브라우저로 띄웁니다. 라즈베리파이의 데스크톱 로그인 때 자동으로 실행됩니다.
#   설치: deploy/kiosk/README.md
# 화면 서버(companion-screen)가 뜰 때까지 기다렸다가 엽니다. 주소는 같은 Pi 안(127.0.0.1)뿐입니다.
set -u
URL=${COMPANION_SCREEN_URL:-http://127.0.0.1:8080/}

for _ in $(seq 1 60); do
  if curl -fsS -o /dev/null --max-time 2 "$URL"; then break; fi
  sleep 2
done

BROWSER=""
for candidate in chromium chromium-browser; do          # Trixie 는 chromium, Bookworm 은 chromium-browser
  if command -v "$candidate" >/dev/null 2>&1; then BROWSER=$candidate; break; fi
done
if [ -z "$BROWSER" ]; then
  echo "chromium not found: sudo apt install chromium" >&2
  exit 1
fi

# --kiosk: 전체 화면, 주소창 없음.  --incognito: 지난번 탭 복원 안내가 뜨지 않게.
exec "$BROWSER" --kiosk --incognito --noerrdialogs --disable-infobars --no-first-run \
  --disable-session-crashed-bubble --disable-features=Translate --overscroll-history-navigation=0 \
  --check-for-update-interval=31536000 "$URL"
