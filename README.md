# CompAnIon, Mac mini version

The CompAnIon prototype rebuilt around the team's **Apple Mac mini (M4, 2024)**, which replaces the Raspberry Pi 5 as the main brain.
The Raspberry Pi version stays as it was in the main project repository ([jjinttaim/companion-conrad](https://github.com/jjinttaim/companion-conrad)); nothing there was changed. This repository holds only the Mac mini version.

![Front view, Raspberry Pi version vs Mac mini version](build/3d-macmini/previews/compare_front.png)

## What is different from the Raspberry Pi version

| | Raspberry Pi version | Mac mini version |
|---|---|---|
| Main brain | Raspberry Pi 5 8GB | Mac mini M4 (team's own) |
| Core base (mm) | 170 × 140 × 56 | 170 × 140 × **71** |
| Core total height (mm) | 148 | **163** |
| Display | 5.5" AMOLED | same, ports turned to the rear |
| IoT-only Wi-Fi | the Pi's own hotspot | a small OpenWrt travel router (planned: GL.iNet GL-MT300N-V2) |
| Speaker | USB speaker inside the core | Mac mini built-in speaker |
| Hood, half mirror, judge box | | unchanged |

## Folder map

| Folder | What | Status |
|---|---|---|
| [`build/3d-macmini/`](build/3d-macmini/) | 3D print files (STL, STEP, DXF), previews, CadQuery script | done (2026-12-10) |
| [`build/purchase-macmini/`](build/purchase-macmini/) | purchase list with links and check boxes (Korean `.xlsx`) and its generator | done, router and USB-C cables being added |
| code, assembly manual, website | Mac mini versions | in progress |

Everything is private. Whether to make anything public is the team's decision.
