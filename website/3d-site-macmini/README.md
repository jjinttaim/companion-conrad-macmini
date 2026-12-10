# CompAnIon 3D scroll site, Mac mini version

The 3D story site with the core swapped for the Mac mini version. It is a new page, https://claude.ai/artifact/5y9LxEqq5VpzxkxkJ2CHUg, and for now only its owner can open it. To show it to anyone else, turn sharing on from the Share menu at the top right of the page.

The original site (Raspberry Pi version) was not touched. Its page, https://claude.ai/artifact/HtENeRPDbJwGC1fL16HRs7, and its folder (`website/3d-site/` in the main project repository) are as they were; this folder started as a copy of that one. After every publish of the new page, the five files of the original page were checked to have the same hashes as before.

| | |
|---|---|
| Slug of the new page | 283b5912-62de-46a9-af64-d11ec1a0402d |
| Published versions | 1796942564-62a0 (11 December 2026, the one live now). The first one, 1796937728-a436, had flickering prints; see "Print flicker" below |
| Page title | CompAnIon (Mac mini version) |
| Source of the real dimensions | the print files in `build/3d-macmini/`. The model here is a concept model for the web, drawn to those numbers |

![First scene, original site and Mac mini version](previews/compare_hero.png)

## What changed

### 3D model

| | Original site | Mac mini version |
|---|---|---|
| Core base height | 56 mm | 71 mm |
| Whole core | 170 × 140 × 148 mm | 170 × 140 × 163 mm |
| Inside the base | Raspberry Pi 5 with cooler, USB speaker | Mac mini M4 (127 × 127 × 50 mm). It rises out of the base in the last scene |
| Front | speaker grille | air intake grille with 13 vertical slots. The three branch LEDs (EXECUTIVE, AUDIT, JUDICIARY) moved up above the Mac mini (62.5 mm high) |
| Sides | horizontal vent slots toward the rear | vertical intake slots on the front half |
| Rear | openings for LAN, USB and USB-C, a vent, the rating label | one window 116 mm wide; the whole rear of the Mac mini shows. The rating label moved to the back of the hood |
| Top panel | MIC hole | no hole. The LED holder hangs under the panel |
| Display | 5 inch, face plane 108 × 64.8 mm | 5.5 inch AMOLED, face plane 121.76 × 68.7 mm (16:9). Its ports face the rear |
| Router | not in the model (a flat icon over the picture) | a yellow box behind the core on the left (58 × 58 × 25 mm, the size of a GL-MT300N-V2) with an IOT WI-FI label plate on its lid (44 × 12 mm, standing 0.4 mm proud). One LAN cable joins it to the Mac mini |
| Lettering on the rear of the judge box | PI LINK | CORE LINK. That USB cable now goes to a USB-C port on the rear of the Mac mini |

The hood, the half mirror and the display have the same shape, 15 mm higher. The rest of the judge box, the camera and the plate are unchanged.

Some things are not drawn: the cables that leave the plate (the Mac mini's power cord, the router's WAN cable and power cable) and the display cables behind the core. The shape of the Mac mini's ports and the corner radius of its outline (assumed 16 mm) are not measured values.

### Page

The router changed the most. On the original site it was a flat icon floating over the picture, with a dotted line running to it from the core. The Mac mini version has a real box wired to the Mac mini, so the Wi-Fi line is gone. The icon now floats 50 mm above the box, tied to it by a short dotted line, and it disappears when the camera turns and the core hides the box. It shows in the first scene and in the approve-button scene, and not in the other six.

The first attempt drew a dotted line from the core to the box. It ran across the top left of the hood and looked like a line drawn on the device, so it was replaced by the icon above the box.

- Camera shots: the core is 15 mm taller, so the aim point of the six scenes that look at the core went up by 5 to 15 mm. The close-up of the central AI turned from −3° to +5° of azimuth, because at −3° the yellow router sat on the edge of the picture. The exploded scene moved in from 0.36 to 0.35.
- Mac mini brightness: while the core is closed the aluminium is dimmed to 13 %, and it returns to full brightness as it lifts out in the exploded scene. The page's lighting casts no shadow inside the base, so at full brightness the silver showed through the intake slots like a barcode.
- Face picture: widened from 800 × 480 to 854 × 480. The centre of the face plane is 107.5 mm high.
- specs.html: the rows Main computer, Screen, Size and Decision time carry the Mac mini values and a row Device Wi-Fi is new. In Devices it can cut only the last sentence differs.
- index.html: only the title and the one-line description differ.
- poster.jpg: taken again from the new first scene. It is the picture shown while loading and when WebGL is not available.
- Print pull: letters and labels are pulled slightly toward the camera as they are drawn, so that the surface under them cannot show through. The original site has no such code. See "Print flicker" below.

The copy of the eight scenes, the scroll rhythm, the approve button, the colours and the fonts are the same as on the original site. The scroll rhythm and the flicker fix of 8 December are described in the original site's README.

## Print flicker

Found while measuring the first published version again, and fixed the same day.

### What showed

In the exploded scene the label on the router's lid went missing in wedge-shaped patches in some frames. It turned out not to be about the router alone. Prints (letters, labels, colour cells, the picture on the lying display) are flat faces 0.013 to 0.07 mm above a surface. Since 8 December the page fits the camera's depth range to the scene, so one step of the depth buffer is about 0.2 µm (0.13 µm in the exploded scene), which on paper is plenty. Even so, under software WebGL the surface took pixels from the print. The depth of a big face or of a long thin triangle wanders by a fraction of one pixel's worth of its slope. The camera sways a little even in a scene that stands still, the lost pixels move with it, and that reads as flicker.

### How it was measured

`tools/printcheck.mjs` takes 30 poses of that sway for each scene and draws, for every pixel, which mesh is seen there, in four ways: as the page draws it, with the pull switched off, with every print pulled hard, and with every print lifted 0.25 mm off its surface. A pixel counts as lost when the last two pictures both show the print there and the page shows the surface under it. Using both keeps their own side effects out: a hard pull paints a print over parts standing in front of it, and a lift shifts its outline a little.

| Measured (240 poses) | Poses where prints lose 4 or more pixels | Lost pixels in the worst pose of each scene, added up |
|---|---|---|
| Original site, 1440 × 900 | 154 | 5,214 |
| Mac mini version with the pull switched off, 1440 × 900 | 154 | 5,903 |
| Mac mini version, 1440 × 900 | 0 | 5 |
| Mac mini version, 390 × 844 | 0 (176 with the pull off) | 1 (2,700) |
| Mac mini version, 390 × 844 at 2 device pixels per pixel | 0 (153) | 5 (4,657) |
| Mac mini version, 1920 × 1080 | 0 (147) | 7 (4,769) |

The worst loser was the picture on the lying display, with more than 1,000 pixels gone in a single pose, followed by the top of the judge box's seal strip and the colour cells and titles on the plate. On the fixed page no pose loses more than 3 pixels. The starting pose differs slightly from run to run, so the numbers move by a few between runs.

### How it was fixed

1. In the model the router's label became a plate 0.5 mm thick. It used to be a flat face 0.029 mm above the lid. The top of the lid is one face with many corners, which is cut into long thin triangles, and the label lost to those. Over 200 poses the label lost more than 10 % of its pixels in 19 poses and more than half in 4. Lifted by 0.1 mm or more it lost none. With the plate, the label is whole in all 200 (the pose that shows the least of it shows 94 % of the median).
2. When the page loads the model it sets polygon offset (−1, −1) on the materials that only prints use. That pulls a print toward the camera by one pixel's worth of its slope at the moment it is drawn; its shape does not change. A mesh thinner than 0.08 mm counts as a print. A print that lies on another print is pulled one step further than the one under it; in this model that is the word on the white tag of the judge box. Search `src/main.js` for `polygonOffset` to find the block.

Some flat faces are not pulled: faces that share their material with solid parts (the front of the camera, the background of the rating label on the back of the hood), see-through faces, and the flock liners inside the hood. Pulling a liner would paint it over the hologram face, which floats 1.5 mm in front of it. `node tools/prints.mjs` lists every flat face, what it lies on and how far it is pulled.

There is one cost. A print covers about one pixel at the foot of a part that stands on it. The largest case is the top of the carrier board in the exploded scene, about 50 pixels over the pin sockets and screw heads together. In the other scenes it stays under 16 pixels.

poster.jpg was taken again too. The first one had caught this effect as a wedge on the lying display.

### The original site

The original site shows the same effect (first row of the table). It was measured on a debug build made from a copy of its main.js; the original folder and the original page were not touched. All of this is software WebGL, so how much of it shows on a real graphics card is not known. If the team wants the same fix on the original site, the block from step 2 can be carried over as it is.

## Folder

| Folder | Contents |
|---|---|
| `site/` | the five published files as they are: index.html, specs.html, poster.jpg, app.js (build output), companion.glb.txt (the model's glb as base64 text) |
| `src/main.js` | the source of app.js. Every place changed from the original main.js carries a `Mac mini version` comment |
| `model/` | the code that builds the model, and its results. See "Model" below |
| `tools/` | scripts to rebuild and to check. See the table below |
| `previews/` | two pictures side by side with the original site, two sheets of the eight scenes (desktop, phone) |

Hashes (sha256) of the five files as published:

```
349a4747a63cd8e28319a5d286805771e48e41a26f7bd872ce3eebc515038197  site/index.html
2dd23bf3ccd5975e948aa07ee7e89ae6f8e465e76809a2b279a1376b14cca47f  site/specs.html
13f369467c0d672d848011c35ebbcb87b3a204fbedbb405910d1c938cccde23d  site/app.js
5f5a59c50482582c6100c72977d368e891ea93afeffa4d5e701756901abefb28  site/companion.glb.txt
f73a156375536a53fcdd0fc76e3fec902a31f13fa1f4ccfc70c98193f489248f  site/poster.jpg
```

### Model

`model/build_scene_macmini.py` builds the whole scene from numbers. It is based on the concept scene of the AMOLED design (`build/3d-amoled/scripts/build_scene.py` in the main project repository) with only the core changed to the Mac mini version; the changes are listed at the top of the file. make_textures.py, cm_states.py and render_views.py are the same files as there. `fonts/` holds four IBM Plex fonts and their OFL licence.

The two .blend files are the same model. Open `CompAnIon_concept_macmini.blend` in Blender 5.3 and `CompAnIon_concept_macmini_blender5.1.blend` in Blender 5.1; Blender 5.1 warns about a newer file when it opens the 5.3 one. The 5.1 file was made by running the same code in Blender 5.1.2, and the two were compared with `tools/blend_sig.py`: the 369 objects (places, vertex positions, material slots), the 7 images, the fonts and the scene settings are the same. The only value that differs is an unused input (the default of Subsurface Scale).

To see the blocked state or the exploded state, edit STATE ("normal" or "blocked") and EXPLODED (0 to 1) at the bottom of the text `cm_states.py` inside the file and press Run Script.

The four pictures in `model/previews/` (hero, rear, exploded, top) are check renders made with Cycles:

```
python3 model/render_views.py -- model/CompAnIon_concept_macmini.blend <output folder> model 60 64 hero,rear,exploded,top
```

### tools

| File | What it does |
|---|---|
| build.sh | rebuilds everything from the textures to the files in site/ |
| export_web_macmini.py | exports the .blend as a glb for the web |
| slim.mjs | drops the 9 V lead that leaves the plate and packs the coordinates into 14 bits |
| gen_specs_macmini.py | writes specs.html |
| shot.mjs, shotpage.mjs | a picture of each scene, a picture of a whole page |
| poster.mjs | takes the poster picture |
| behave.mjs, press.mjs, keytest2.mjs | checks of scrolling and links, the approve button, the keyboard |
| flick.mjs, flick_analyze.py | grab a run of frames in each scene and count the pixels that flip |
| debug_build.sh | makes the debug copy that printcheck.mjs and prints.mjs need: the same page with one extra line that lets a script reach the camera and the scene |
| printcheck.mjs | counts the pixels that prints lose to the surface under them, by scene and pose (see "Print flicker") |
| prints.mjs | lists the flat faces: what each lies on and how far the page pulls it |
| routericon.mjs | where the router's icon is in each scene, how visible it is, and whether it sits on another icon |
| glbdiff.mjs | compares two glb files part by part |
| blend_sig.py | writes the contents of a .blend as an order-independent list (to compare two files) |

The check scripts start `/usr/bin/google-chrome` headless. Set the port with the `PORT` environment variable (default 8765). printcheck.mjs and prints.mjs look at the debug copy: make it with `bash tools/debug_build.sh <folder>`, serve that folder on another port and run `PORT=<that port> node tools/printcheck.mjs`.

## Rebuild

Needs Python 3.13 with `pip install bpy pillow` (built with bpy 5.3.1) and Node 22 with `npm ci`.

1. `bash tools/build.sh <work folder>` makes the textures, the model, the glb, `site/companion.glb.txt`, `site/app.js` and `site/specs.html` in one go, in about 5 seconds. Keep the work folder outside this folder.
2. If the model did not change, start from the export of `model/CompAnIon_concept_macmini.blend`: follow build.sh from its export_web_macmini.py line.
3. Serve the site with `cd site && python3 -m http.server 8765` and take the eight scenes with `node tools/shot.mjs <picture folder> 1440 900 all`. For a phone use 390 844.
4. Take the poster with `node tools/poster.mjs poster.png`, convert it to a 1600 × 1000 JPEG at quality 82 and put it at `site/poster.jpg`.

There is one case where the bytes change. Building the model from scratch gives the same shapes, but the vertex order of about 30 parts (screws, rounded bodies) can differ, and with it the hash of companion.glb.txt. The published companion.glb.txt was exported from the `CompAnIon_concept_macmini.blend` in this folder, so exporting that file again gives the hash above. app.js and specs.html built from the code in this folder also match the hashes above (all three were checked). To see whether a rebuilt model has the same shapes, use `node tools/glbdiff.mjs a.glb b.glb`.

## What was checked

All in headless Chrome on the work machine, with the 3D drawn by software WebGL, and all of it again on the version that is live now (1796942564-62a0).

- The eight scenes were looked at one by one at 1440 × 900 and 390 × 844. The sheets are `previews/scenes_desktop.png` and `previews/scenes_phone.png`.
- behave.mjs, press.mjs and keytest2.mjs were run side by side with the original site and their output is the same to the letter. They cover snapping, the wheel, links, Tab, deep links, no WebGL, reduced motion, the approve button and the keyboard.
- Whether prints lose pixels to the surface under them was measured at four picture sizes, 240 poses each. The results are in the table under "Print flicker".
- The folder was copied elsewhere and set up from nothing with `npm ci`. companion.glb.txt exported from the .blend in this folder, and app.js and specs.html built again, came out with the hashes above. With the model also built from scratch, 30 parts differed in point order only, and the print measurement of that build at 1440 × 900 gave 0 poses and 5 pixels (146 poses and 6,531 pixels with the pull off).
- Twelve frames were grabbed in each scene and the pixels that flip twice or more were counted (the whole picture is 1,296,000 pixels). This number also holds the shimmer of small letters as the camera sways and the effects that are there on purpose (the face in the hacked scene, the radio rings). The judge scene changes a lot from run to run with the beat of the radio rings: three runs gave 1,464 to 1,599 for the original site and 1,768 to 4,336 for the Mac mini version, and the large values sat on the rings.

| Scene | hero | turn | exec | audit | judge | hacked | holds | inside |
|---|---|---|---|---|---|---|---|---|
| Original site | 572 | 903 | 544 | 1983 | 1528 | 1052 | 784 | 1045 |
| Mac mini version | 263 | 744 | 487 | 1769 | 4336 | 1057 | 379 | 823 |

- The router's icon has opacity 1.00 in the first scene and the approve-button scene and 0 in the other six, and does not sit on another icon. Checked at desktop and phone size.
- The specs page does not overflow sideways at widths of 1440 and 390.
- Without WebGL only the copy moves, over the poster picture.
- After publishing, the sha256 of the five files on the server matched `site/`. The files of the original page were the same as before.
- The published version was opened in the artifact viewer (the one inside the work environment) far enough to see the page start and the fonts and the poster appear. WebGL is off in that viewer, so the 3D could not be seen running there.

## Not verified

- The 3D of the published page running in a real browser (Chrome and Safari on a Mac, a phone). Every check above used software WebGL. How much the print flicker showed on a real graphics card before the fix is not known either.
- The shape and place of the Mac mini's ports and the corner radius of its outline. They are values for the picture.
- The size and colour of the router box follow the GL-MT300N-V2. Another model would look different.

## Publishing

The five files in `site/` are published as a page artifact. A republish names the slug above and the version it replaces. When a newly built app.js replaces the old one whole, the server can refuse with a 409; the original site's README explains that case and the way around it under its publishing notes. The second publish on 11 December changed only app.js, companion.glb.txt and poster.jpg and was not refused. Nothing is published to the original page (its slug starts with 88b96471).
