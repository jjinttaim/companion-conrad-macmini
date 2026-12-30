# CompAnIon website

The product website: the 3D story, the apps, the printed prototype, the team page and the specs. Vercel serves the `public/` folder as it is, with no build step. A push to `main` updates the live site.

| Path | What it is |
|---|---|
| `public/` | The finished site. `index.html`, `team.html`, `prototype.html`, `specs.html`, the 3D code and model, photos and timelapses |
| `source/content.json` | Everything the team fills in: names, roles, story, film link, sign-up form link, app links |
| `source/build_draft.py` | Writes the four pages into `public/` (with `team_page.py` and `prototype_page.py`) |
| `source/base/` | The earlier pages that the script starts from |
| `source/src/main.js` | Source of `public/app.js` (three.js) |
| `vercel.json` | Tells Vercel to serve `public/` without building |

## Change the text

An empty value in `content.json` shows a dashed box on the page. Once a person has a name, their other empty boxes are left out. The site and this repository are public, so never add emails, phone numbers, addresses or birthdays. Fill it in, then run this from this folder:

    python3 source/build_draft.py source/base source/base/sections.html public web

## Change the 3D code

    cd source && npm install
    npx esbuild src/main.js --bundle --minify --format=esm --target=es2020 --define:MODEL_CHARS="$(wc -c < ../public/companion.glb.txt)" --outfile=../public/app.js

## Keep in mind

- The "Download for Mac" button downloads the disk image from this repository's `main` branch. It breaks if the repository becomes private or if `build/companion-code-2026-12-11-macapp/macapp/dist/CompAnIon.dmg` moves.
- `public/app-store-badge.svg` is Apple's own file. Do not recolor, redraw or animate it.
- The judge chip and the devices in the app screens are simulated, and the pages say so. Do not add test results before the tests have run.
- The bars on the specs page show the simulation in [`experiments/audit-conditions-2026-12-30/`](../../experiments/audit-conditions-2026-12-30/) under a "Simulation" label. `build_draft.py` holds the values and checks them against that folder's `results/summary_table.csv`. Keep the label until the test has run on real traffic.
