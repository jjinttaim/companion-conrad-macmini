#!/bin/bash
# Make a debug copy of the site for tools/printcheck.mjs and tools/prints.mjs: the same page, not minified, with
# one extra line that exposes the camera, the renderer and the scene as window.__dbg. Nothing in site/ is touched.
#   bash tools/debug_build.sh <out_dir> [main.js]      then serve <out_dir> and point the tool's PORT at it
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${1:?out dir}"
SRC="${2:-$HERE/src/main.js}"
mkdir -p "$OUT"
cp "$HERE/site/index.html" "$HERE/site/specs.html" "$HERE/site/poster.jpg" "$HERE/site/companion.glb.txt" "$OUT/"
python3 - "$SRC" "$HERE/src/_main_dbg.js" <<'PY'
import sys
s = open(sys.argv[1], encoding='utf-8').read()
a = "  const camera = new THREE.PerspectiveCamera(24, 1, 0.005, 20);"
assert s.count(a) == 1, 'camera line not found'
s = s.replace(a, a + "\n  window.__dbg = { camera, renderer, scene, THREE, get M() { return M; }, get tgt() { return tgt; } };")
open(sys.argv[2], 'w', encoding='utf-8').write(s)
PY
N=$(wc -c < "$OUT/companion.glb.txt")
(cd "$HERE" && npx esbuild src/_main_dbg.js --bundle --format=esm --target=es2020 --define:MODEL_CHARS="$N" --outfile="$OUT/app.js" --log-level=warning)
rm "$HERE/src/_main_dbg.js"
echo "debug build in $OUT (model chars $N)"
