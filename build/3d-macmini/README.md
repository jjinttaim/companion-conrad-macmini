# CompAnIon core, Mac mini version (core base revision 2, top panel revision 3)

3D print files for the CompAnIon prototype with the team's **Apple Mac mini (M4, 2024, 127 × 127 × 50 mm)** inside the AI core instead of a Raspberry Pi 5.
The original Raspberry Pi design lives in the main project repository and is unchanged; this repository holds only the Mac mini version.

Every STL is already in print orientation and prints **without supports**, like the original set.

> **Files to print now**: the core base is **`core_base_macmini_v2.stl`** and the top panel is **`core_top_panel_AMOLED55_macmini_v3.stl`**. The other 11 parts are byte-for-byte the same as in the first commit, so parts that are already printed can be used.
> **Do not print the older files.** The revision 1 core base and top panel had two design mistakes, and the revision 2 top panel (`..._v2.stl`) made the display cables awkward to plug in (see below). They were removed from this folder and remain in the git history only. The core base is still revision 2 and does not have to be printed again.

![Front view, original vs Mac mini version](previews/compare_front.png)

## Display sockets checked (11 December; no printed part changed)

While choosing the display cable for the purchase list, the AMOLED's sockets were checked against the pictures on Waveshare's wiki and product page (Rev2.1 and Rev3.1) and its dimension drawing.

- The outline (140.40 × 74.76 mm) and the active area (121.76 × 68.70 mm) match the design values. The HDMI socket is where the design has it.
- The micro-USB socket right next to the HDMI socket is labelled **Power**. The display's USB cable goes there. The socket labelled **Touch** sits near the opposite corner and faces the short edge; CompAnIon uses no touch input, so it stays empty.
- The plug check in the print script now uses the Power socket position measured on the picture. Every overlap is still 0 and all 13 STL files are byte-for-byte unchanged. **Nothing needs to be printed again.**
- The assembly manual was corrected. The early 11 December edition said to plug the USB into a "TOUCH" socket and drew a "DC" socket beside it that does not exist. The current edition names the Power socket, and the 17 pictures that show the back of the display were drawn again with the real layout.

## What revision 3 changes (top panel only, 11 December)

Found while drawing the wiring step of the assembly manual, by calculating whether the plugs can actually be pushed in.

- The revision 2 panel had a 13.5 mm deep **tongue** under its rear edge, leaving only a 5 mm slot above the Mac mini. The display lies with its ports facing the rear, and that tongue stood 23 mm behind the HDMI socket.
  - The HDMI adapter (about 30 mm long) could not be plugged in once the display was seated in the panel; it had to be fitted first.
  - **A straight micro-USB plug could not be used at all** (only a right-angle one).
- Revision 3 has no tongue. The rear edge of the panel fills only the top 3 mm of the rear window (the panel's own thickness), and **an opening 15.6 mm high and 116 mm wide stays above the Mac mini.** The HDMI adapter and the USB plug go straight in and out from behind, and a straight plug works.
- The two rear screw blocks are 14 mm tall instead of 11.5 mm. A finished lid put down on a table stands on these two blocks and the LED holder, and the HDMI adapter does not touch the table (0.9 mm clear, by calculation).
- **The core base, the gauge and every other part are unchanged** (the rebuilt files are byte-identical).

A revision 2 panel that is already printed can still be used: plug the HDMI adapter into the display before seating the display, and use a right-angle plug on the display's USB cable. Reprinting is recommended (2 h 34 min, 42 g).

## What revision 2 fixed (core base and top panel, 10 December)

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
- Why 15 mm taller: the Mac mini (50 mm) stands on the floor right under the display. Gaps above the Mac mini: 3.1 mm to the display's HDMI adapter, 10.8 mm to the display PCB, 5.1 mm to the LED holder.

## What changed from the original design

![Section](previews/section.png)

- **Core base** (`core_base_macmini_v2.stl`)
  - 56 → 71 mm tall. The Mac mini stands on the floor, located by two front stops and four side guides (0.6 mm clearance).
  - **One big rear window** (116 mm wide, from the floor to just above the Mac mini). All rear ports (power, Ethernet, HDMI, 3 × Thunderbolt) are reachable, and the **hot air leaving the rear of the Mac mini's foot goes straight out**. The window is narrower than the Mac mini (127 mm), so it cannot come out backwards.
  - The window is cut as an open-top U (no long bridge when printing). Only its top 3 mm is filled by the rear edge of the top panel, so a **15.6 mm high cable opening** stays above the Mac mini: the display's HDMI adapter and USB plug go in from behind, and the cables drop straight down to the back of the Mac mini.
  - The front speaker grille becomes a **taller air-intake grille** (z 9 to 56). The Mac mini pulls air in at the front and sides of its foot.
  - 12 intake slots on the front half of each side wall (none near the rear exhaust).
  - The three LED windows move up above the Mac mini (z 62.5), with the EXECUTIVE / AUDIT / JUDICIARY labels. The light pipes are glued in from the front.
  - Four columns in the corners (the old rear-middle column hit the Mac mini). The two front columns take the screws from the top.
- **Top panel** (`core_top_panel_AMOLED55_macmini_v3.stl`): AMOLED only.
  - It carries the **LED holder** under its front edge (three LEDs pushed in from behind) and two **screw blocks** under its rear corners (they are also the lid's feet when it is put down).
  - The display is turned 180° so its **ports face the rear** (the HDMI ribbon goes straight back). Display window and clips are the same as before.
- **Mac mini rear gauge** (`macmini_rear_gauge.stl`, 51 min): a plate with a window as wide as the one in the rear wall. Hold it against the Mac mini before printing the 12-hour core base. The gauge is unchanged from revision 2: its window (55.1 mm high) is lower than the real opening (65.6 mm), but every port of the Mac mini is below that, so it does not need to be printed again.
- All other parts are **the same shape** as the original files. They are included so this folder is a complete set.

![Rear](previews/rear.png)

## Parts to print

| File | What | Time | Filament |
|---|---|---|---|
| `fit_test_coupon.stl` | fit test coupon (same as original) | 39 min | 10 g |
| `macmini_rear_gauge.stl` | Mac mini rear gauge (before the core base) | 51 min | 15 g |
| `core_base_macmini_v2.stl` | core base (**revision 2**) | 12 h 27 min | 192 g |
| `core_top_panel_AMOLED55_macmini_v3.stl` | top panel, AMOLED (**revision 3**) | 2 h 34 min | 42 g |
| `hood_shell.stl` | hologram hood | 8 h 28 min | 143 g |
| `hood_back_plate.stl` | hood back plate | 2 h 1 min | 38 g |
| `judge_shell.stl` | judge box body | 8 h 47 min | 141 g |
| `judge_lid.stl` | judge box lid | 2 h 2 min | 35 g |
| `judge_deck.stl` | ESP32-S3 + ATECC608 deck | 27 min | 7 g |
| `judge_io_plate_jacks.stl` or `judge_io_plate_slot.stl` | judge box rear plate (one of them) | about 1 h | 16 to 18 g |
| `light_pipes_x5.stl` | 5 LED light pipes (clear or translucent) | 7 min | 1 g |
| `amoled_clip_x2.stl` | 2 AMOLED clips | 4 min | 1 g |

- **Total**: one full set about 38 h and 623 g (original: 36 h, 600 g). One 1 kg spool of PLA is enough.
- Times are PrusaSlicer 2.7 at normal speed, same settings as the original (`scripts/pla_standard.ini`: 0.4 nozzle, 0.2 mm layers, 3 walls, 15 % gyroid, no supports). **A P1S takes roughly half** (core base about 6 h).
- Material: matte black PLA. If the Mac mini will run LLMs for long periods, print **the core base in PETG**: the Mac mini's bottom and rear air get warm, and PLA softens from about 55 to 60 °C.
- Print tips are the same as the original: do not rotate the parts, elephant-foot compensation 0.1 to 0.15 mm, 5 mm brim on the hood. The top panel lies upside down on the bed (its top face down, the LED holder and the screw blocks pointing up).

## Check first (before the 12-hour core base)

The Mac mini size is Apple's official 127 × 127 × 50 mm, but **the port positions are not measured.**

1. Print `macmini_rear_gauge.stl` (51 min) and hold it against the back of the Mac mini. All ports should show inside the gauge's 116 × 55.1 mm window and plugs should go in freely. The tick marks at both sides show the Mac mini's 50 mm height.
2. Measure the Mac mini. If it is taller than 50 mm, change `MINI_H` (the margin above it to the HDMI adapter is 3.1 mm).
3. When the AMOLED arrives, check that its sockets are laid out as in the pictures (the Power socket right next to HDMI). Before assembly, connect only HDMI and the Power socket and check that a picture appears (see assumptions).

## Laser cutting (DXF)

Same as the original: `DXF/half_mirror_161x120_3mm.dxf` (half mirror, 6 mm corner chamfers) and `DXF/judge_window_80x68_2mm.dxf` (seal window). Copied unchanged.

## Small parts that change

| Part | Original (Pi) | Mac mini version |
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

The illustrated assembly manual is [`조립설명서/CompAnIon_조립설명서_맥미니.pdf`](%EC%A1%B0%EB%A6%BD%EC%84%A4%EB%AA%85%EC%84%9C/CompAnIon_%EC%A1%B0%EB%A6%BD%EC%84%A4%EB%AA%85%EC%84%9C_%EB%A7%A5%EB%AF%B8%EB%8B%88.pdf) (in Korean, A4 landscape, 26 pages: 16 steps for the core, 12 for the judge box, then cabling and setup; the code that draws it is in [`조립설명서/source/`](%EC%A1%B0%EB%A6%BD%EC%84%A4%EB%AA%85%EC%84%9C/source/)). Below is the same order in words only. The manual splits these 11 steps into 16.

![Assembly manual, page 7: lowering the Mac mini in](%EC%A1%B0%EB%A6%BD%EC%84%A4%EB%AA%85%EC%84%9C/previews/page07_%EB%A7%A5%EB%AF%B8%EB%8B%88%EB%84%A3%EA%B8%B0.png)

**Core base**

1. Turn the core base over and stick on four rubber feet.
2. Turn it upright and glue three light pipes into the square windows of the front wall **from outside**, flush with the surface (a tiny drop of superglue).
3. **Lower the Mac mini straight in from above**, ports towards the rear window, between the front stops and the side guides.

**Lid (top panel + display + LEDs + hood)**

4. Lay the top panel upside down, place the AMOLED with its **ports towards the rear edge (the side with the two screw blocks)**, and fasten the two clips with M2.5 × 8.
5. Push three LEDs all the way into the LED holder at the front of the panel **from behind**. Starting from the hole nearest the middle of the panel: green (EXECUTIVE), purple (AUDIT), white (JUDICIARY). Seen from the front of the finished core this reads green, purple, white from left to right.
6. Stick the flocking sheet inside the hood, slide in the half mirror, put the panel assembly on the upside-down hood and fasten it with four M3 × 8 from the panel side.
7. Still upside down, plug the HDMI adapter and the USB cable into the display and tidy the LED wires. They can also be plugged in later through the rear opening, but there is more room for fingers now.

**Joining**

8. Turn the lid upright in your hands, let the HDMI ribbon, the display USB cable and the LED wires hang out to the rear and **lower the lid straight down** onto the base. The cables simply drop into the U-shaped window of the rear wall. The slots of the LED holder pass over the light pipes as it comes down. If the lid with its cables has to be put down on a table for a moment, stand it on the two rear blocks and the LED holder, gently: the HDMI adapter is only about 1 mm off the table.
9. Two M3 × 12 **from the top** at the front corners and two M3 × 10 **from the rear** into the holes at both ends of the rear wall. The screws cut their own thread in the PLA: turn gently and stop when they stop.
10. Close the hood with the back plate (four M3 × 8).
11. Plug in at the back: HDMI ribbon into the Mac mini's HDMI; display USB, LED power and the judge box's USB-C into the three Thunderbolt ports; Ethernet to the router; the power cord last. The two front USB-C ports and the headphone jack of the Mac mini are inside the case and cannot be used.

**Hold the Mac mini when unplugging a cable.** It is located only by the front stops and side guides; at the rear nothing holds it except that the window is narrower than the Mac mini. A firm pull on a cable can drag it back a few millimetres (push it forward again).

**Power button**: on the bottom of the Mac mini at the rear-left corner seen from the front. From behind, reach in at the bottom right of the window. For exhibitions, run `sudo pmset -a autorestart 1` once on the Mac mini so it turns on by itself when power comes back.

**LED power**: the Mac mini has no 5 V pin like the Pi. Step 6 of the assembly manual suggests always-on LEDs: a USB-C to USB-A adapter (in the purchase list) in a Thunderbolt port, and a spare USB-A cable cut open, its red 5 V and black GND wires going to the LEDs through one 330 Ω resistor each. A USB-C cable that is simply cut open may give no 5 V: the Mac mini only powers a port when it sees the CC resistor of a device, and the adapter has that resistor. To switch the LEDs from code, a small USB board such as a Raspberry Pi Pico is needed instead.

## Airflow

- In: front grille (13 slots) and front-half side slots (12 per side), to the front and sides of the Mac mini's foot.
- Out: rear of the Mac mini's foot, straight out of the big rear window.
- Gaps around the Mac mini: 18.7 mm to each side wall, 7.4 mm to the front wall. Apple's operating range is 10 to 35 °C.
- With rubber feet 5 mm or taller, the floor slots (under the gaps beside the Mac mini) also let air in (optional).

## What was checked (all by calculation; nothing has been printed or tried on a real Mac mini yet)

- Every STL is a closed mesh, nothing starts in mid-air (no supports), everything fits a 256 mm bed.
- Overlap volume 0 between: the Mac mini (with 0.6 mm extra height) and the core base, top panel and display; the display with its HDMI adapter and the base and panel; the top panel (LED holder, screw blocks) and the base and hood; the three LEDs and three light pipes and the base and panel; the half mirror and the hood and panel; the hood and its back plate and the base.
- **Putting the Mac mini in**: a square-cornered Mac mini box lifted straight up from 0 to 80 mm in 2 mm steps never overlaps the base.
- **Closing the lid**: the top panel with its LEDs lifted from 0 to 20 mm never overlaps the base or the light pipes.
- **Plugging in (revision 3)**: the HDMI adapter and a straight micro-USB plug (8 × 11 × 30 mm plus cable) pulled straight back up to 40 mm from their seated position never overlap the panel, the base or the Mac mini. The straight USB plug has 2.2 mm above it to the panel and 4.8 mm below it to the Mac mini. Run again on 11 December with the USB plug at the Power socket position measured on the maker's picture: still 0.
- The lid on a table: it stands on the rear blocks (14 mm) and the LED holder (10.5 mm); the HDMI adapter (12.5 mm) stays 0.9 mm above the table.
- Thread engagement: 8.8 mm for the M3 × 12 in the front columns, 6.9 mm for the M3 × 10 in the panel blocks.
- In revision 3, the 12 STLs other than the top panel (core base revision 2 and the gauge included) are byte-identical to the files committed before. The 11 parts that never changed are byte-identical to the revision 1 STLs. Ten of them (all but the gauge) have the same shape as the original Raspberry Pi set: eight are byte-identical, and the hood and its back plate differ only in file bytes (rebuilt 15 mm higher; surface distance 0.0000 mm).
- One slicer warning: PrusaSlicer says "Thin fragile part, consider enabling supports" for the core base (revision 1 too). It is about the 2.2 mm bars of the intake grille and side slots, which are tied in at both ends; print without supports.
- Raw output: `scripts/check/build_report_v3.txt` (revision 2: `build_report_v2.txt`; the 11 December run with the measured display sockets: `build_report_v3_2026-12-11_display_sockets.txt`). The calculation showing that revision 1 does not go together: `scripts/check/insert_check_rev1.py` and its result table.

## Not verified (assumptions)

- Exact rear port positions, foot size and plan-view corner radius of the Mac mini (port shapes in the pictures are illustrative). From revision 2 on it goes together whatever the corner radius is, but how far the Mac mini can be dragged back by a cable depends on it (about 4 mm for a 16 mm radius).
- The AMOLED's sockets: their places were checked on 11 December against Waveshare's product pictures (see "Display sockets checked" above). HDMI: 11.9 mm from the display's centre line, mouth 8.3 mm inside the glass edge. Power: 32.2 mm from the centre line, 10.0 mm inside the edge (measured on a picture, about ±0.5 mm). Thickness from Waveshare's wiki (4.8 mm to the PCB, 11 mm including the HDMI holder). Not yet seen on a real unit: the sockets' height, the size of the FPC adapter and of the plug, and which board revision the team will receive. The wiki does not say in words that the display runs with only the Power socket connected, so check that when it arrives. With the open rear of revision 3 a small shift along the edge does not matter; display plus adapter must not hang more than 15 mm below the panel (12.5 mm now, 3.1 mm above the Mac mini).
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
