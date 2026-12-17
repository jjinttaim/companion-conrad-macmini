#!/usr/bin/env bash
# iPhone Duo 시뮬레이터에서 앱의 화면을 자세마다 찍습니다 (macOS 러너, Xcode 27.1 이상).
#   접힘(바깥 화면) → 펼침(안쪽 화면, 세로로 든 책 모양) → 펼친 채 돌림(안쪽 화면, 가로)
# 접고 펴기와 돌리기는 hinge(artemnovichkov/hinge, MIT)를 씁니다. simctl 에는 그 명령이 없어서,
# hinge 는 시뮬레이터 안에서 Xcode 의 Device Hub 와 같은 HID 신호를 보냅니다 (공개되지 않은 방법이라 Xcode 가 바뀌면 깨질 수 있음).
#
# 사용: duo_shots.sh <Duo UDID> <"CompAnIon Home.app"> <hinge 스크립트> <나갈 폴더>
set -uo pipefail

DUO="$1"
APP="$2"
HINGE="$3"
OUT="$4"
BUNDLE="io.github.jjinttaim.companion"
TABS="home talk records stats settings"
mkdir -p "$OUT"
LOG="$OUT/duo.log"
: > "$LOG"

say() { echo "$*" | tee -a "$LOG"; }
hinge() { bash "$HINGE" -d "$DUO" "$@" 2>&1 | tee -a "$LOG"; }

posture() {
    say "--- posture ($1)"
    hinge posture
    xcrun simctl io "$DUO" enumerate >> "$LOG" 2>&1 || true
}

shoot() {   # shoot <자세 이름>
    local pose="$1" tab
    for tab in $TABS; do
        xcrun simctl launch --terminate-running-process "$DUO" "$BUNDLE" -uiDemo ko -uiTab "$tab" >> "$LOG" 2>&1
        sleep 5
        hinge screenshot "$OUT/$pose-$tab.png" > /dev/null || say "screenshot failed: $pose-$tab"
    done
    xcrun simctl launch --terminate-running-process "$DUO" "$BUNDLE" -uiDemo ko -uiSetup >> "$LOG" 2>&1
    sleep 4
    hinge screenshot "$OUT/$pose-setup.png" > /dev/null || say "screenshot failed: $pose-setup"
}

say "Duo $DUO, app $APP"
xcrun simctl install "$DUO" "$APP" 2>&1 | tee -a "$LOG"
xcrun simctl ui "$DUO" appearance dark || true
# 설치 뒤 첫 실행은 느려서(12/12 run 2: 5초 뒤에도 빈 화면) 한 번 미리 띄웠다가 끔
xcrun simctl launch "$DUO" "$BUNDLE" -uiDemo ko >> "$LOG" 2>&1
sleep 15
xcrun simctl terminate "$DUO" "$BUNDLE" >> "$LOG" 2>&1 || true
posture start

# 1) 접힘: 바깥 화면 (탭 막대가 옆 세로 줄로 감)
hinge -t 5 close
sleep 8
posture folded
shoot outer

# 2) 펼침: 안쪽 화면 (세로 잠금은 무시되고 앱이 넓게 펼쳐짐)
hinge -t 5 open
sleep 10
posture open
shoot inner

# 3) 펼친 채 돌림: 안쪽 화면을 다른 방향으로
hinge orient landscape-left || say "orient landscape-left failed"
sleep 8
posture rotated
shoot inner-rotated

hinge orient portrait || true
hinge -t 5 close || true
ls -l "$OUT" | tee -a "$LOG"
exit 0
