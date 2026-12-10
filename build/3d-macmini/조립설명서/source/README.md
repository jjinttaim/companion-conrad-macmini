# Rebuilding the assembly manual (Mac mini version)

The code that makes `../CompAnIon_조립설명서_맥미니.pdf` (the assembly manual: Korean, A4 landscape, 26 pages). It works the same way as the manual of the Raspberry Pi version; that manual and its code were not changed.

The printed parts in the pictures have the same dimensions as the print files: they are built by loading `../../scripts/companion_print_macmini.py` as it is (core base revision 2, top panel revision 3). Bought parts (Mac mini, display, router, screws, cables) are simple stand-in models, drawn only well enough to be recognised.

## Changing only the text

The 65 pictures are in `img/`, so nothing has to be drawn again.

1. Put the fonts into `fonts/` (see "Fonts" below).
2. Edit the text in `build_manual_macmini.py`. It is written in page order.
3. `python3 build_manual_macmini.py new_name.pdf`

Needs Python 3, reportlab, Pillow and fontTools. It takes a few seconds and ends with `pages 26`. If it prints a line starting with "글꼴에 없는 글자" (a character the font does not have) or "그림 없음" (a missing picture), fix that character or picture name.

## Drawing the pictures again

For when the dimensions of the print files changed, or a scene (angle, arrows, labels) needs changing.

    export MANUAL_WORK=/tmp/companion_manual_macmini    # work folder (this is the default)
    python3 build_meshes_macmini.py                     # 1. 145 parts as STL, each in its assembled position
    python3 make_shots_macmini.py                       # 2. settings of the 65 scenes, into shots/ in the work folder
    bash run_all.sh c03_mini c16_cables                    # 3. draw only the scenes that changed
    python3 build_manual_macmini.py new_name.pdf        # 4. the PDF

- Step 1 needs cadquery 2.8 and trimesh, and uses `../../scripts/companion_print_macmini.py`. If that file is somewhere else, set `MACMINI_GEN=<path>`.
- Step 3 needs bpy 5.3 installed with pip (Blender, Cycles on the CPU), numpy, scipy, OpenEXR and Pillow. Several scene names can be given; to draw everything again: `bash run_all.sh $(ls $MANUAL_WORK/shots | sed 's/.json//')`. On 4 cores the 65 pictures took about 14 minutes (3 s for a part picture, 20 to 30 s for a step picture, 1 min for the cover).
- For a quick trial, put `MANUAL_RES_SCALE=0.5` in front to draw at half size.
- Step 4 uses a newly drawn picture from the work folder when there is one, and the picture in this folder's `img/` otherwise. When everything is right, move the new pictures (both the png and the json) into `img/`.

## Files

| File | What it does |
| --- | --- |
| `build_meshes_macmini.py` | builds every part in its assembled position and writes it as STL |
| `make_shots_macmini.py` | the list of scenes: new parts, parts already fitted, how far the new parts are lifted, camera, arrows, labels |
| `render_shot.py` | draws one scene (same method as the original manual) |
| `run_all.sh` | draws several scenes one after another |
| `lib.py` | PDF drawing helpers (text, boxes, arrows, life-size screw drawings) |
| `build_manual_macmini.py` | the content and layout of the 26 pages |
| `woff2ttf.py` | prepares the fonts |
| `face.png` | the face reflected in the display on the cover and on the last page |
| `img/` | the 65 pictures that are in the PDF now (png) and the positions of their arrows and labels (json) |
| `shots/` | the 65 scene settings those pictures were drawn from |

## Fonts

IBM Plex Sans KR, IBM Plex Sans and IBM Plex Mono (OFL 1.1). The font files are not included here. They come from the woff files in the npm packages `@ibm/plex-sans-kr` 1.1.0, `@ibm/plex-sans` 2.0.0 and `@ibm/plex-mono` 2.5.0, unpacked to ttf.

    npm pack @ibm/plex-sans-kr@1.1.0 @ibm/plex-sans@2.0.0 @ibm/plex-mono@2.5.0
    # unpack each of the three tgz files into its own folder, then
    python3 woff2ttf.py fonts \
      <plex-sans-kr>/package/fonts/complete/woff/hinted/IBMPlexSansKR-{Regular,Light,Medium,SemiBold,Bold}.woff \
      <plex-sans>/package/fonts/complete/woff/IBMPlexSans-{Bold,SemiBold}.woff \
      <plex-mono>/package/fonts/complete/woff/IBMPlexMono-{Medium,SemiBold}.woff

To use a folder other than `fonts/`, set `MANUAL_FONTS=<folder>`.

## How the pictures are drawn (same as the original manual)

Parts fitted in the current step are drawn in their real colour with bold black lines; parts fitted earlier are light grey with thin lines. The lines are taken from render passes (object number, normal, depth). Coordinates: the centre of the core is x = y = 0, the underside of the base is z = 0, the front is -y, and +x is to the right when seen from the front.

## Keep in mind

- Every picture is drawn from calculation. Nothing has been printed and assembled for real yet.
- The positions of the Mac mini's ports and the sizes of the plugs were not measured on the real parts. The display's (AMOLED) sockets were placed from Waveshare's product pictures (11 December): the micro-USB socket right next to HDMI is labelled Power and the display's USB cable goes there; the Touch socket is near the opposite corner and stays empty. The manual says so on pages 2, 8, 12 and 15.
- Corrected on 11 December: the earlier edition said to plug the display's USB into a "TOUCH" socket and drew a "DC" socket beside it that does not exist. Eight passages now name the Power socket, and the 17 pictures that show the back of the display were drawn again (the AMOLED part of `build_meshes_macmini.py` and the step 11 labels).
- The 5 V supply for the front LEDs (a USB-C adapter and a cut USB-A cable) and the wiring of the judge box's front indicators are marked "제안" (suggestion). They are not in the code and were not tested.
- The commands on the setup pages (24 and 25) were taken from `deploy/macos/README.md` and `deploy/router/README.md` in the code folder. They have not been run on a real Mac or router yet.
- All screws are hex-socket button heads: a 2 mm key for M3 and a 1.5 mm key for M2.5.
