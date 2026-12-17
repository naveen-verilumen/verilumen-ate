# LBC M10 - Vite + React front end

Unzip so the folder becomes `tools/load_board_configurator/frontend/`. Adds files only (no repo file is overwritten).

## Run
`nvm use 20.18.3` then, in `frontend/`:
* `npm ci` · `npx tsc --noEmit` · `npx vitest run` · `npm run build` (writes `dist/`)
* dev: start the API (`python -m app.main`, port 8009), then `npm run dev`. Vite proxies `/api` and `/health` (override with `LBC_API`).
* embed: open the page with `?embed=1` (forces dark, hides the title).

## What is here
Five pages as in the Streamlit prototype: Project, Pin list, Tester resources, Results, Report. Data comes only from the M9 API;
`source` (live/demo) and an "assumption" badge on card capacities are shown. Editing a card value sends only the changed value as `card_overrides`.
The advisor result is polled via `/api/jobs/{id}` with a progress bar; advisor risks are merged into the Risk tab and the report page.

## Things I could not check (no repo access) - please do these
1. **`@verilumen/ui`**: I did not have `packages/verilumen_ui`. `vite.config.ts` adds the alias only if `../../../packages/verilumen_ui` exists. `src/index.css` defines the colour tokens itself and has a TODO to `@import "@verilumen/ui/tailwind.css"`; `src/chartTheme.ts` is a local stand-in for the shared one. Swap both, then look at it next to another agent.
2. **Fonts**: system font stack only (offline). Add the platform woff2 files if the other agents use them.
3. **Extra devDependencies** beyond the plan's list, all exact: `@testing-library/dom`, `jsdom` (26.1.0, because newer jsdom needs a newer Node than 20.18.3), `@types/react`, `@types/react-dom`, `@types/node`. Check them against repo conventions. I built with Node 22, not 20.18.3.
4. **Iframe in DashboardShell** (M10.8) and `mount_spa` are not tested. `base: "./"` is set so assets resolve under the mount.
5. Not visually inspected in a browser: only type check, unit tests and the build were run.
