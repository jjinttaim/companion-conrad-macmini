#!/bin/bash
# 장면을 차례로 그린다. 쓰는 법: MANUAL_WORK=<작업 폴더> bash run_all.sh 장면1 장면2 ...
# (장면 이름은 <작업 폴더>/shots/ 의 json 파일 이름. 4코어 기준 큰 그림 한 장에 20~30초, 부품 그림 3초, 표지 1분쯤)
HERE="$(cd "$(dirname "$0")" && pwd)"
WORK="${MANUAL_WORK:-/tmp/companion_manual_macmini}"
mkdir -p "$WORK/log" "$WORK/img"
for k in "$@"; do
  s=$(date +%s)
  python3 "$HERE/render_shot.py" "$WORK/shots/$k.json" > "$WORK/log/$k.txt" 2>&1
  rc=$?
  e=$(date +%s)
  echo "$k rc=$rc $((e-s))s" >> "$WORK/log/progress.log"
done
echo "ALL DONE $(date -u +%H:%M:%S)" >> "$WORK/log/progress.log"
