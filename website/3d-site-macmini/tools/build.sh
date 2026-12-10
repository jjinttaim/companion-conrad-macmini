#!/bin/bash
# Rebuild the Mac mini version of the 3D site from its sources.
#   bash tools/build.sh <work_dir> [fonts_dir]
# <work_dir> is a scratch folder for the textures, the .blend and the .glb files (not inside this folder).
# [fonts_dir] holds IBMPlexSans-SemiBold.ttf, IBMPlexSans-Bold.ttf, IBMPlexMono-Medium.ttf and
# IBMPlexMono-SemiBold.ttf; the default is model/fonts. Needs: python3 with bpy and Pillow, node, `npm ci`.
# Writes site/companion.glb.txt, site/app.js and site/specs.html. site/index.html and site/poster.jpg are
# kept as they are (poster.jpg is made with tools/poster.mjs).
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
WORK="${1:?work dir}"
FONTS="${2:-$HERE/model/fonts}"
mkdir -p "$WORK/tex"
python3 "$HERE/model/make_textures.py" "$WORK/tex" "$FONTS"
python3 "$HERE/model/build_scene_macmini.py" -- "$WORK/tex" "$FONTS" "$WORK/CompAnIon_concept_macmini.blend" "$HERE/model"
python3 "$HERE/tools/export_web_macmini.py" -- "$WORK/CompAnIon_concept_macmini.blend" "$WORK/companion.glb"
node "$HERE/tools/slim.mjs" "$WORK/companion.glb" "$WORK/companion_q.glb"
base64 -w0 "$WORK/companion_q.glb" > "$HERE/site/companion.glb.txt"
N=$(wc -c < "$HERE/site/companion.glb.txt")
(cd "$HERE" && npx esbuild src/main.js --bundle --minify --format=esm --target=es2020 --define:MODEL_CHARS="$N" --outfile=site/app.js)
python3 "$HERE/tools/gen_specs_macmini.py" "$HERE/site/specs.html"
echo "model chars: $N"
