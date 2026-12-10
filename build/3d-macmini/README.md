# CompAnIon core, Mac mini version (revision 2)

3D print files for the CompAnIon prototype with the team's **Apple Mac mini (M4, 2024, 127 × 127 × 50 mm)** inside the AI core instead of a Raspberry Pi 5.
The original Raspberry Pi design lives in the main project repository and is unchanged; this repository holds only the Mac mini version.

Every STL is already in print orientation and prints **without supports**, like the original set.

> **Do not print the revision 1 core base and top panel.** `core_base_macmini.stl` and `core_top_panel_AMOLED55_macmini.stl` from the first commit had two design mistakes (see below) and were removed from this folder; they remain in the git history only.
> Print the two files whose names end in **`_v2`**. The other 11 parts are byte-for-byte the same as in revision 1, so parts that are already printed can be used.

![Front view, original vs Mac mini version](previews/compare_front.png)

## What revision 2 fixes

Both mistakes were found while preparing the assembly manual, by calculating whether the parts can actually be put together by hand.

1. **The Mac mini did not go in.** In revision 1 the LED holder was part of the base, on the inside of the front wall, and reached 2.6 mm past the Mac mini's front face, so the Mac mini caught on it when lowered in. The ledges at the top of the rear wall caught its rear corners too. It only fitted if the Mac mini's plan-view corner radius was about 20 mm or more, and that radius has not been measured.
2. **The core had to be turned upside down.** Revision 1 fastened the top panel with four screws from under the base. That means flipping the core with a loose Mac mini (about 0.7 kg) inside, which then drops onto the display.

Revision 2:

- **The LED holder hangs from the top panel.** It lifts off with the lid, so nothing in the open base reaches over the Mac mini's footprint. The Mac mini **drops straight in**, even if its corners were square.
- The rear ledges are gone. The panel sits on four corner columns and the front ledge.
- **Screws from the top and the rear.** Two M3 × 12 from the top at the front corners and two M3 × 10 from the rear through the rear wall. Nothing is screwed from below and the core is never turned over.
- So **the lid (hood + top panel + display + LEDs) lifts off in one piece.** When the Mac mini is needed elsewhere, undo four screws and lift the lid.

The look and outer size are the same as revision 1, apart from two screw heads on the front corners of the top and two on the rear wall.

## Outer dimensions (mm), compared with the original

| | Original (Pi 5) | Mac mini version |
|---|---|---|
| Core base | 170 × 140 × **56** | 170 × 140 × **71** (+15) |
| Core total height (with hood) | **148** | **163** |
| Footprint | 170 × 140 | unchanged |
| Hood, hood back plate, half mirror | | unchanged |
| Judge box | 160 × 100 × 62 (+ lid) | unchanged |

- The largest part is 170 × 140 × 71, so everything prints in **one piece on a Bambu Lab P1S** (256 × 256 bed). Nothing has to be split.
- Why 15 mm taller: the Mac mini (50 mm) stands on the floor right under the display. Gaps above the Mac mini: 3.1 mm to the display's HDMI adapter, 10.8 mm to the display PCB, 4.1 mm to the LED holder.

## What changed from the original design

![Section](previews/section.png)

- **Core base** (`core_base_macmini_v2.stl`)
  - 56 → 71 mm tall. The Mac mini stands on the floor, located by two front stops and four side guides (0.6 mm clearance).
  - **One big rear window** (116 mm wide, from the floor to just above the Mac mini). All rear ports (power, Ethernet, HDMI, 3 × Thunderbolt) are reachable, and the **hot air leaving the rear of the Mac mini's foot goes straight out**. The window is narrower than the Mac mini (127 mm), so it cannot come out backwards.
  - The window is cut as an open-top U (no long bridge when printing). A **tongue** on the top panel closes it above a **5 mm cable slot**, where the display's HDMI ribbon and the USB cables leave the case.
  - The front speaker grille becomes a **taller air-intake grille** (z 9 to 56). The Mac mini pulls air in at the front and sides of its foot.
  - 12 intake slots on the front half of each side wall (none near the rear exhaust).
  - The three LED windows move up above the Mac mini (z 62.5), with the EXECUTIVE / AUDIT / JUDICIARY labels. The light pipes are glued in from the front.
  - Four columns in the corners (the old rear-middle column hit the Mac mini). The two front columns take the screws from the top.
- **Top panel** (`core_top_panel_AMOLED55_macmini_v2.stl`): AMOLED only.
  - It carries the rear **tongue** that closes the window, the **LED holder** under its front edge (three LEDs pushed in from behind) and two **screw blocks** under its rear corners.
  - The display is turned 180° so its **ports face the rear** (the HDMI ribbon goes straight back). Display window and clips are the same as before.
- **Mac mini rear gauge** (`macmini_rear_gauge.stl`, 51 min): a plate with the same window as the rear wall. Hold it against the Mac mini before printing the 12-hour core base.
- All other parts are **the same shape** as the original files. They are included so this folder is a complete set.

![Rear](previews/rear.png)

## Parts to print

| File | What | Time | Filament |
|---|---|---|---|
| `fit_test_coupon.stl` | fit test coupon (same as original) | 39 min | 10 g |
| `macmini_rear_gauge.stl` | Mac mini rear gauge (before the core base) | 51 min | 15 g |
| `core_base_macmini_v2.stl` | core base (**revision 2**) | 12 h 27 min | 192 g |
| `core_top_panel_AMOLED55_macmini_v2.stl` | top panel, AMOLED (**revision 2**) | 2 h 47 min | 46 g |
| `hood_shell.stl` | hologram hood | 8 h 28 min | 143 g |
| `hood_back_plate.stl` | hood back plate | 2 h 1 min | 38 g |
| `judge_shell.stl` | judge box body | 8 h 47 min | 141 g |
| `judge_lid.stl` | judge box lid | 2 h 2 min | 35 g |
| `judge_deck.stl` | ESP32-S3 + ATECC608 deck | 27 min | 7 g |
| `judge_io_plate_jacks.stl` or `judge_io_plate_slot.stl` | judge box rear plate (one of them) | about 1 h | 16 to 18 g |
| `light_pipes_x5.stl` | 5 LED light pipes (clear or translucent) | 7 min | 1 g |
| `amoled_clip_x2.stl` | 2 AMOLED clips | 4 min | 1 g |

- **Total**: one full set about 38 h and 627 g (original: 36 h, 600 g). One 1 kg spool of PLA is enough.
- Times are PrusaSlicer 2.7 at normal speed, same settings as the original (`scripts/pla_standard.ini`: 0.4 nozzle, 0.2 mm layers, 3 walls, 15 % gyroid, no supports). **A P1S takes roughly half** (core base about 6 h).
- Material: matte black PLA. If the Mac mini will run LLMs for long periods, print **the core base in PETG**: the Mac mini's bottom and rear air get warm, and PLA softens from about 55 to 60 °C.
- Print tips are the same as the original: do not rotate the parts, elephant-foot compensation 0.1 to 0.15 mm, 5 mm brim on the hood. The top panel lies upside down on the bed (its top face down, the LED holder and tongue pointing up).

## Check first (before the 12-hour core base)

The Mac mini size is Apple's official 127 × 127 × 50 mm, but **the port positions are not measured.**

1. Print `macmini_rear_gauge.stl` (51 min) and hold it against the back of the Mac mini. All ports should show inside the 116 × 55.1 mm window and plugs should go in freely. Tick marks are 50 mm apart.
2. Measure the Mac mini. If it is taller than 50 mm, change `MINI_H` (the margin above it to the HDMI adapter is 3.1 mm).
3. When the AMOLED arrives, check its HDMI socket position (taken from the concept model, see assumptions).

## Laser cutting (DXF)

Same as the original: `DXF/half_mirror_161x120_3mm.dxf` (half mirror, 6 mm corner chamfers) and `DXF/judge_window_80x68_2mm.dxf` (seal window). Copied unchanged.

## Small parts that change

| Part | Original (Pi) | Mac mini version, revision 2 |
|---|---|---|
| M3 × 12 screws | 4 (top panel, from under the base) | **2** (top panel, from the top at the front corners) |
| M3 × 10 screws | 4 (judge box lid) | **6** (judge box lid 4 + core rear wall 2) |
| M2.5 × 6 screws | 12 (Pi 4, relay 4, LCD 4; 8 with AMOLED) | **4** (relay only; the AMOLED clips still use 2 × M2.5 × 8) |
| FPC HDMI cable | micro-HDMI end (for the Pi) | **straight full-size HDMI male end** (the Mac mini has a full-size HDMI port) |
| USB speaker | inside the core | dropped (Mac mini built-in speaker; add an external one if it is too quiet) |
| Pi cooler, Pi power supply | needed | not needed (one Mac mini power cord) |

- Everything else (11 × M3 × 8, 4 × M2.5 × 10, rubber feet, LEDs, flocking sheet) is as in the original guide. The quantities in the Mac mini purchase list (`build/purchase-macmini/`: 10 × M3 × 12, 10 × M3 × 10) are enough.
- The screws in the purchase list are hex-socket button-head screws. That head normally takes a **2 mm hex key for M3 and a 1.5 mm hex key for M2.5**. They are stainless, so a magnetic driver does not hold them.

## Assembly (core only; the judge box is unchanged)

An illustrated assembly manual (PDF) for the Mac mini version is in preparation. The order, for now:

**Core base**

1. Turn the core base over and stick on four rubber feet.
2. Turn it upright and glue three light pipes into the square windows of the front wall **from outside**, flush with the surface (a tiny drop of superglue).
3. **Lower the Mac mini straight in from above**, ports towards the rear window, between the front stops and the side guides.

**Lid (top panel + display + LEDs + hood)**

4. Lay the top panel upside down, place the AMOLED with its **ports towards the tongue**, and fasten the two clips with M2.5 × 8.
5. Push three LEDs all the way into the LED holder at the front of the panel **from behind**. Starting from the hole nearest the middle of the panel: green (EXECUTIVE), purple (AUDIT), white (JUDICIARY). Seen from the front of the finished core this reads green, purple, white from left to right.
6. Stick the flocking sheet inside the hood, slide in the half mirror, put the panel assembly on the upside-down hood and fasten it with four M3 × 8 from the panel side. In this position plug the HDMI adapter and the USB cable into the display and tidy the LED wires.
7. Turn it upright and close the hood with the back plate (four M3 × 8).

**Joining**

8. Let the HDMI ribbon, the display USB cable and the LED wires hang out to the rear and **lower the lid straight down** onto the base. The cables leave through the 5 mm slot under the tongue. The slots of the LED holder pass over the light pipes as it comes down.
9. Two M3 × 12 **from the top** at the front corners and two M3 × 10 **from the rear** into the holes at both ends of the rear wall. The screws cut their own thread in the PLA: turn gently and stop when they stop.
10. Plug in at the back: HDMI ribbon into the Mac mini's HDMI; display USB, LED power and the judge box's USB-C into the three Thunderbolt ports; Ethernet to the router; the power cord last. The two front USB-C ports and the headphone jack of the Mac mini are inside the case and cannot be used.

**Hold the Mac mini when unplugging a cable.** It is located only by the front stops and side guides; at the rear nothing holds it except that the window is narrower than the Mac mini. A firm pull on a cable can drag it back a few millimetres (push it forward again).

**Power button**: on the bottom of the Mac mini at the rear-left corner seen from the front. From behind, reach in at the bottom right of the window. For exhibitions, run `sudo pmset -a autorestart 1` once on the Mac mini so it turns on by itself when power comes back.

**LED power**: the Mac mini has no 5 V pin like the Pi. For always-on LEDs take 5 V from USB; to switch them from code, use a small USB board such as a Raspberry Pi Pico. A USB-C cable that is simply cut open may give no 5 V: the Mac mini only powers a port when it sees the CC resistors of a device.

## Airflow

- In: front grille (13 slots) and front-half side slots (12 per side), to the front and sides of the Mac mini's foot.
- Out: rear of the Mac mini's foot, straight out of the big rear window.
- Gaps around the Mac mini: 18.7 mm to each side wall, 7.4 mm to the front wall. Apple's operating range is 10 to 35 °C.
- With rubber feet 5 mm or taller, the floor slots (under the gaps beside the Mac mini) also let air in (optional).

## What was checked (all by calculation; nothing has been printed or tried on a real Mac mini yet)

- Every STL is a closed mesh, nothing starts in mid-air (no supports), everything fits a 256 mm bed.
- Overlap volume 0 between: the Mac mini (with 0.6 mm extra height) and the core base, top panel and display; the display with its HDMI adapter and the base and panel; the top panel (LED holder, screw blocks) and the base and hood; the three LEDs and three light pipes and the base and panel; the half mirror and the hood and panel.
- **Putting the Mac mini in**: a square-cornered Mac mini box lifted straight up from 0 to 80 mm in 2 mm steps never overlaps the base.
- **Closing the lid**: the top panel with its LEDs lifted from 0 to 20 mm never overlaps the base or the light pipes.
- Thread engagement: 8.8 mm for the M3 × 12 in the front columns, 6.9 mm for the M3 × 10 in the panel blocks.
- The 11 unchanged parts are byte-identical to the revision 1 STLs. Ten of them (all but the gauge) have the same shape as the original Raspberry Pi set: eight are byte-identical, and the hood and its back plate differ only in file bytes (rebuilt 15 mm higher; surface distance 0.0000 mm).
- One slicer warning: PrusaSlicer says "Thin fragile part, consider enabling supports" for the core base (revision 1 too). It is about the 2.2 mm bars of the intake grille and side slots, which are tied in at both ends; print without supports.
- Raw output: `scripts/check/build_report_v2.txt`. The calculation showing that revision 1 does not go together: `scripts/check/insert_check_rev1.py` and its result table.

## Not verified (assumptions)

- Exact rear port positions, foot size and plan-view corner radius of the Mac mini (port shapes in the pictures are illustrative). Revision 2 goes together whatever the corner radius is, but how far the Mac mini can be dragged back by a cable depends on it (about 4 mm for a 16 mm radius).
- The AMOLED's HDMI socket position and the size of the FPC adapter: concept-model values plus the thickness from Waveshare's wiki (4.8 mm to the PCB, 11 mm including the HDMI holder). Waveshare's drawing PDF could not be opened. If the adapter is longer than expected it could touch the panel's tongue, so measure the AMOLED and the FPC kit before printing the top panel if they arrive first.
- Whether the Mac mini's built-in speaker is loud enough inside the case.
- No part has been printed and test-fitted yet.

## Rebuild

```
pip install cadquery==2.8.0
python3 scripts/companion_print_macmini.py out_dir scripts/fonts
python3 scripts/make_dxf.py dxf_dir
```

The top of `scripts/companion_print_macmini.py` has named numbers for the Mac mini size (`MINI_W`, `MINI_D`, `MINI_H`), clearances (`MINI_CLEAR`, `MINI_H_TOL`), base height (`TP_Z0`) and rear window width (`RWIN_HX`). Change them to measured values and run it again; it also prints the overlap, drop-in and lid checks.

- `STEP/_assembly_amoled_macmini.step`: assembled state with Mac mini, display and half mirror dummies. Good for viewing in Fusion, Onshape or FreeCAD.
- `_check/`: meshes in assembly position (for checking, not for printing).
- `scripts/preview/`: scripts for the preview pictures (bpy 5.3, PIL) and the print check `check_print.py`.
- `scripts/check/`: check results and the revision 1 insertion calculation.

![Exploded view](previews/exploded.png)
