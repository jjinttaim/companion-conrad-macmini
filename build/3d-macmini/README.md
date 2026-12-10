# CompAnIon core, Mac mini version

3D print files for the CompAnIon prototype with the team's **Apple Mac mini (M4, 2024, 127 × 127 × 50 mm)** inside the AI core instead of a Raspberry Pi 5.
The original Raspberry Pi design (`build/3d/print/` in the main project repository) is unchanged; this folder holds only the Mac mini version.

Every STL is already in print orientation and prints **without supports**, like the original set.

![Front view, original vs Mac mini version](previews/compare_front.png)

## Outer dimensions (mm)

| | Original (Pi 5) | Mac mini version |
|---|---|---|
| Core base | 170 × 140 × **56** | 170 × 140 × **71** (+15) |
| Core total height (with hood) | **148** | **163** |
| Footprint | 170 × 140 | unchanged |
| Hood, hood back plate, half mirror | | unchanged |
| Judge box | 160 × 100 × 62 (+ lid) | unchanged |

- The largest part is 170 × 140 × 71, so everything prints in **one piece on a Bambu Lab P1S** (256 × 256 bed). Nothing has to be split.
- Why 15 mm taller: the Mac mini (50 mm) stands on the floor right under the display. Gaps: Mac mini top to the display's HDMI adapter 3.1 mm, to the display PCB 10.8 mm.

## What changed

![Section](previews/section.png)

- **Core base** (`core_base_macmini.stl`, new)
  - 56 → 71 mm tall. The Mac mini stands on the floor, located by two front stops and four side guides (0.6 mm clearance).
  - **One big rear window** (116 mm wide, from the floor to just above the Mac mini). All rear ports (power, Ethernet, HDMI, 3 × Thunderbolt) are reachable, and the **hot air leaving the rear of the Mac mini's foot goes straight out**. The window is narrower than the Mac mini (127 mm), so it cannot slide out backwards.
  - The window is cut as an open-top U (no long bridge when printing). A **tongue** on the top panel closes it above a **5 mm cable slot**, where the display's HDMI ribbon and USB cable leave the case.
  - The front speaker grille becomes a **taller air-intake grille** (z 9 to 56). The Mac mini pulls air in at the front and sides of its foot.
  - 12 intake slots on the front half of each side wall (none near the rear exhaust).
  - The three branch LEDs move up above the Mac mini (z 62.5), with the EXECUTIVE / AUDIT / JUDICIARY labels.
  - Top-panel columns moved to the four corners (the old rear-middle column hit the Mac mini). Screws still go in from under the base (M3 × 12).
- **Top panel** (`core_top_panel_AMOLED55_macmini.stl`, new): AMOLED only. It has the rear tongue, and the display is turned 180° so its **ports face the rear** (the HDMI ribbon goes straight back). Display window and clips are the same as before.
- **Mac mini rear gauge** (`macmini_rear_gauge.stl`, new, 51 min): a plate with the same window as the rear wall. Hold it against the Mac mini before printing the 12-hour core base.
- All other parts are **identical** to the original files (checked by volume and size). They are included so this folder is a complete set.

![Rear](previews/rear.png)

## Parts to print

| File | What | Time | Filament |
|---|---|---|---|
| `fit_test_coupon.stl` | fit test coupon (same as original) | 39 min | 10 g |
| `macmini_rear_gauge.stl` | Mac mini rear gauge (**new**, before the core base) | 51 min | 15 g |
| `core_base_macmini.stl` | core base (**new**) | 12 h 12 min | 185 g |
| `core_top_panel_AMOLED55_macmini.stl` | top panel, AMOLED (**new**) | 2 h 29 min | 42 g |
| `hood_shell.stl` | hologram hood | 8 h 28 min | 143 g |
| `hood_back_plate.stl` | hood back plate | 2 h 1 min | 38 g |
| `judge_shell.stl` | judge box body | 8 h 47 min | 141 g |
| `judge_lid.stl` | judge box lid | 2 h 2 min | 35 g |
| `judge_deck.stl` | ESP32-S3 + ATECC608 deck | 27 min | 7 g |
| `judge_io_plate_jacks.stl` or `judge_io_plate_slot.stl` | judge box rear plate (one of them) | about 1 h | 16 to 18 g |
| `light_pipes_x5.stl` | 5 LED light pipes (clear or translucent) | 7 min | 1 g |
| `amoled_clip_x2.stl` | 2 AMOLED clips | 4 min | 1 g |

- **Total**: one full set about 37.5 h and 615 g (original: 36 h, 600 g). One 1 kg spool of PLA is enough.
- Times are PrusaSlicer 2.7 at normal speed, same settings as the original (`scripts/pla_standard.ini`: 0.4 nozzle, 0.2 mm layers, 3 walls, 15 % gyroid, no supports). **A P1S takes roughly half** (core base about 6 h).
- Material: matte black PLA. If the Mac mini will run LLMs for long periods, print **the core base in PETG**: the Mac mini's bottom and rear air get warm, and PLA softens from about 55 to 60 °C.
- Print tips are the same as the original: do not rotate the parts, elephant-foot compensation 0.1 to 0.15 mm, 5 mm brim on the hood.

## Check first (before the 12-hour core base)

The Mac mini size is Apple's official 127 × 127 × 50 mm, but **the plan-view corner radius and the port positions are not measured.**

1. Print `macmini_rear_gauge.stl` (51 min) and hold it against the back of the Mac mini. All ports should show inside the 116 × 55.1 mm window and plugs should go in freely. Tick marks are 50 mm apart.
2. Measure the Mac mini. If it is taller than 50 mm, change `MINI_H` (the margin above it to the HDMI adapter is 3.1 mm).
3. When the AMOLED arrives, check its HDMI socket position (taken from the concept model, see assumptions).

## Laser cutting (DXF)

Same as the original: `DXF/half_mirror_161x120_3mm.dxf` (half mirror, 6 mm corner chamfers) and `DXF/judge_window_80x68_2mm.dxf` (seal window). Copied unchanged.

## Small parts that change

| Part | Original | Mac mini version |
|---|---|---|
| M2.5 × 6 screws | 12 (Pi 4, relay 4, LCD 4; 8 with AMOLED) | **4** (relay only; the AMOLED clips still use 2 × M2.5 × 8) |
| FPC HDMI cable | micro-HDMI end (for the Pi) | **straight full-size HDMI male end** (the Mac mini has a full-size HDMI port) |
| USB speaker | inside the core | dropped (Mac mini built-in speaker; add an external one if it is too quiet) |
| Pi cooler, Pi power supply | needed | not needed (one Mac mini power cord) |

Everything else (M3 screws, rubber feet, LEDs, flocking sheet) is as in the original guide.

## Assembly (core only; the judge box is unchanged)

1. Four rubber feet under the core base.
2. **Lower the Mac mini in from above**, back towards the rear window, between the front stops and side guides.
3. Push the three LEDs into the holder from behind and fit three light pipes from the front.
4. Build the top-panel and hood assembly as in the original guide, but place the AMOLED with its **ports towards the rear (tongue side)**.
5. Lead the HDMI ribbon and the display USB cable back through the **5 mm slot under the tongue** while lowering the hood assembly onto the base, then fix it with four M3 × 12 from under the base.
6. Plug in at the back: Mac mini power, (Ethernet), HDMI ribbon into the Mac mini's HDMI, display USB into a Thunderbolt port. The two front USB-C ports and the headphone jack are inside the case and cannot be used (the 3 Thunderbolt ports: display power, judge chip, LED board).

**Power button**: on the bottom of the Mac mini at the rear-left corner seen from the front. From behind, reach in at the bottom right of the window. For exhibitions, run `sudo pmset -a autorestart 1` once on the Mac mini so it turns on by itself when power comes back.

**LEDs**: the Mac mini has no 5 V pin like the Pi. For always-on LEDs take 5 V from a USB cable; to switch them from code, use a small USB board such as a Raspberry Pi Pico.

## Airflow

- In: front grille (13 slots) and front-half side slots (12 per side), to the front and sides of the Mac mini's foot.
- Out: rear of the Mac mini's foot, straight out of the big rear window.
- Gaps around the Mac mini: 18.7 mm to each side wall, 7.4 mm to the front wall. Apple's operating range is 10 to 35 °C.
- With rubber feet 5 mm or taller, the floor slots (under the gaps beside the Mac mini) also let air in (optional).

## What was checked

- Every STL is a closed mesh, nothing starts in mid-air (no supports), everything fits a 256 mm bed.
- Overlap volume 0 between the Mac mini (with 0.6 mm extra height) and the core base, top panel and display; between the display with its HDMI adapter and the base and panel; between the half mirror and the hood and panel.
- The 9 unchanged parts have the same volume and size as the original STLs.

## Not verified (assumptions)

- The Mac mini's plan-view corner radius (16 mm assumed; the guides touch only the straight part of the sides), exact rear port positions, and foot size. Port shapes in the pictures are illustrative.
- The AMOLED's HDMI socket position and the FPC adapter thickness: concept-model values plus the thickness from Waveshare's wiki (4.8 mm to the PCB, 11 mm including the HDMI holder). Waveshare's drawing PDF could not be opened.
- Whether the Mac mini's built-in speaker is loud enough inside the case.

## Rebuild

```
pip install cadquery==2.8.0
python3 scripts/companion_print_macmini.py out_dir scripts/fonts
python3 scripts/make_dxf.py dxf_dir
```

The top of `scripts/companion_print_macmini.py` has named numbers for the Mac mini size (`MINI_W`, `MINI_D`, `MINI_H`), clearances (`MINI_CLEAR`, `MINI_H_TOL`), base height (`TP_Z0`) and rear window width (`RWIN_HX`). Change them to measured values and run it again; it also prints an overlap report.

- `STEP/_assembly_amoled_macmini.step`: assembled state with Mac mini, display and half mirror dummies. Good for viewing in Fusion, Onshape or FreeCAD.
- `_check/`: meshes in assembly position (for checking, not for printing).
- `scripts/preview/`: scripts for the preview pictures (bpy 5.3, PIL) and the print check `check_print.py`.

![Exploded view](previews/exploded.png)
