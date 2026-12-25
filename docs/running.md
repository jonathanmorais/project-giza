# Run locally

**Start with `web/arena.html` in your browser.** It reads all eight versioned designs, calculations and reviews from local files. The five guided labs work best on the local HTTP server below. Start the guided sequence at `/index.html` or use `/twin.html#lab` for the full 3D controls.

Python 3.12, standard library only. From the repository root:

```sh
python3 experiment.py
python3 -m http.server 8714 --bind 127.0.0.1 --directory web
```

Open http://127.0.0.1:8714/ in a browser. The first command compares the analytical model to 10,000 horizontal slices for each scenario and regenerates `web/run.json`. A relative discrepancy above 1e-7 fails the check.

Visit `/interior.html` for EXP-003B or follow the 3D interior link. The 3D page also works directly in a browser without a server.

## Digital twin & beam laboratory

Open `web/twin.html` in a WebGL 2 browser, or use `/twin.html` on the server above. The bundle includes Three.js (see [license](../twin/THREE-LICENSE.txt)); it makes no third-party requests to render. A local server gives browser storage a stable origin. The `#beams`, `#site` and `#ramp` URL fragments open specific scenes.

To regenerate the two deterministic grids, run these commands from `twin/` with Node.js and npm:

```sh
npm ci
node sweep.js hill
node sweep.js haul
npm test
npm run build
```

The hill JSON contains the grid counts and a single least-flagged example for each height, preferring larger volume on ties. The haul JSON includes extrema and the fixed baseline slice, not every combination. The export button captures the current model inputs, display anchors, preview event order, view, probes and selected load calculation. Save/restore retains a single view locally; JSON is for analysis, not a video or an import format.

## Construction clock
Open `web/replay.html` or use `/replay.html` on the local server. It replays event logs from [one simulated hauling lane](../experiments/construction-clock/README.md) and can move backward. The scenarios marked "Tools" compare it with [Gabriel's drums, levers and small pyramids](../experiments/lane-tools/README.md). To view other inputs, run `python3 make_log.py my-case.json --teams 5` in that experiment's folder and open the file on the page. Run `npm run replay` in `twin/` after changing the logs or the viewer.

## Shaft assembly
Open `web/modules.html` or use `/modules.html#ks15` on the local server. The bundle is self-contained apart from its neighboring HTML file. Run `node twin/module-test.js` to recompute distances and band counts and check both end-plane variants from the published numerical inputs. `npm run build` in `twin/` builds both browser bundles. Inspection of the original drawing is a separate step; source artwork and private research ledgers are not bundled.

## Recompute the tournament without any model calls

From the repository root with Python 3.12:

```sh
python3 -m unittest competition.test_screen
python3 -m competition.assemble
```

The second command rebuilds the results from archived responses, the benchmark, the curated evidence index and editorial audits. It checks hashes and ordering, not historical truth. T-001 is a control and T-002 is an idealized mechanics comparison. AI output is unverified data; do not treat raw proposals as directions for moving physical loads. The public lab has no account access or paid orchestration backend.


## Field Lab and construction yard

The [native macOS preview](../native/README.md) runs the elevated construction trial, Command Camp, F and H without a browser. The companion web playground is at `/yard.html` on the local static server. Select a team or append `#H` for open search, `#F` for water, or `#I` for the tower. `npm run yard` in `twin` rebuilds the web bundle. Node 22.12+ recommended. This bundles the local Three.js distribution of Ammo.js (Bullet, zlib license).
