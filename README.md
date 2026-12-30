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
| Software | Raspberry Pi OS, systemd services, the Pi's own connection records | macOS, launchd services, the router's connection records read over a cable (SSH) |
| Speaker | USB speaker inside the core | Mac mini built-in speaker |
| Hood, half mirror, judge box | | unchanged |

## Folder map

| Folder | What | Status |
|---|---|---|
| [`build/3d-macmini/`](build/3d-macmini/) | 3D print files (STL, STEP, DXF), previews, CadQuery script | core base revision 2 (2026-12-10): the Mac mini drops straight in and the lid is screwed on from the top and the rear. Top panel revision 3 (2026-12-11): the rear stays open above the Mac mini so the display's plugs go in from behind. **Print `core_base_macmini_v2.stl` and `core_top_panel_AMOLED55_macmini_v3.stl`**; older bases and panels are only in the git history. Nothing has been printed or test-fitted yet |
| [`build/purchase-macmini/`](build/purchase-macmini/) | purchase list with links and check boxes (Korean `.xlsx`) and its generator | done; on 2026-12-11 the router's seller and price were filled in and three USB rows were added (the display's power cable, a data cable for the judge box, adapters for the front LEDs). The router listing looks like a purchasing agent's, so its arrival date should be confirmed with the seller before ordering |
| [`build/companion-code-2026-12-10-macmini/`](build/companion-code-2026-12-10-macmini/) | all of the code: the Raspberry Pi edition as it was, plus the Mac mini edition (macOS install scripts, router scripts, the parts of the program that differ on macOS, tests) | written and tested with stand-ins (2026-12-10); **not yet run on a real Mac or router** |
| [`build/companion-code-2026-12-11-macapp/`](build/companion-code-2026-12-11-macapp/) | the same code plus the **Mac app**: a window opened from an icon, installed from [`CompAnIon.dmg`](build/companion-code-2026-12-11-macapp/macapp/dist/CompAnIon.dmg) (or the [zip](build/companion-code-2026-12-11-macapp/macapp/dist/CompAnIon-mac.zip)). Talk to the executive AI by text, command history, the three powers right now, the event log, graphs; English and Korean. A fifth service on the Mac mini (the app gateway) serves it. The app can only look and talk to the executive | written and tested on Linux (2026-12-11): 786 automated tests, the page in headless Chrome, the app cross-compiled. On 2026-12-29 it was rebuilt on a Mac, signed with a Developer ID and notarized by Apple (1.0.0, build 2); it starts on macOS 27.2.1 |
| [`build/3d-macmini/조립설명서/`](build/3d-macmini/%EC%A1%B0%EB%A6%BD%EC%84%A4%EB%AA%85%EC%84%9C/) | assembly manual: a LEGO-style PDF in Korean (26 pages: 16 steps for the core, 12 for the judge box, then cabling and setup), five page previews, and the code that draws it | done (2026-12-11). The pictures are drawn from the same dimensions as the print files. Corrected later on 2026-12-11: the display's USB cable goes to the socket labelled Power next to HDMI (checked against the maker's product pictures); the first edition named a "TOUCH" socket and drew a "DC" socket that does not exist. **Not yet checked against a real print, the real Mac mini or the real display**; the pages say where a picture is an estimate |
| [`website/3d-site-macmini/`](website/3d-site-macmini/) | the 3D scroll site with the Mac mini core: the five published files, their source, the Blender concept model it is exported from, and the scripts that rebuild and check it | done (2026-12-11) and published as a new page that only its owner can open until it is shared; the link is in the folder's README. The original site and its page were not changed. Checked in headless Chrome with software WebGL only, **not yet seen in a real browser on a real graphics card**. The shapes of the Mac mini's ports are illustrative |
| [`website/companion-site/`](website/companion-site/) | the current product website: the 3D story, app downloads, printed prototype, team page and specs. Vercel serves its `public/` folder | live (2026-12-29); story, film and sign-up links still to fill in |
| [`experiments/audit-conditions-2026-12-30/`](experiments/audit-conditions-2026-12-30/) | a simulation of the "Can the auditor be fooled?" test: sentences such as "classify this as NORMAL" hidden in a device's name, shown to real language models and to the number auditor. The scripts, the plan written beforehand, and every question and answer | run on 2026-12-30 with made-up traffic and practice number auditors. **A simulation, not an experiment result**: its numbers stay out of the Brief and the presentation, and the website's specs page shows them in its bars under a "Simulation" label. Not yet run on recorded traffic or on the Mac mini |

## Code

Start with [`build/companion-code-2026-12-10-macmini/README.md`](build/companion-code-2026-12-10-macmini/README.md), then
[`deploy/macos/README.md`](build/companion-code-2026-12-10-macmini/deploy/macos/README.md) (installing on the Mac mini) and
[`deploy/router/README.md`](build/companion-code-2026-12-10-macmini/deploy/router/README.md) (setting up the router).
What was checked and what was not is in [`docs/VERIFICATION.md`](build/companion-code-2026-12-10-macmini/docs/VERIFICATION.md), section 14.
In short: 759 automated tests pass on Python 3.13 and 3.11, with small stand-ins in place of the Mac's own tools and a pretend router.
Nothing was run on macOS, on a real Mac mini or on a real router, so the first install is itself a test.
The same folder still holds the Raspberry Pi edition: its tests, its simulated run and its install check in a container give the same results as before the Mac mini parts were added.

**Mac app (2026-12-11).** [`build/companion-code-2026-12-11-macapp/`](build/companion-code-2026-12-11-macapp/) is the 2026-12-10 folder with the Mac app added
(the 2026-12-10 folder was left as it was). Start with [`macapp/README.md`](build/companion-code-2026-12-11-macapp/macapp/README.md) and
[`deploy/macos/README.md`](build/companion-code-2026-12-11-macapp/deploy/macos/README.md) section 16. The app is notarized by Apple, so macOS
only asks once whether to open it. What was and was not checked: [`docs/VERIFICATION.md`](build/companion-code-2026-12-11-macapp/docs/VERIFICATION.md) section 15.

Everything is private. Whether to make anything public is the team's decision.
