# Development

## Layout

| Path | What |
|---|---|
| `backend/` | Python, FastAPI, managed with uv. Model and validation (`model.py`), YAML loader, API, CLI, mock generators (`mockgen.py`, and `mocklayers.py` for the layered sample), where a site goes on the map (`places.py`), and the one rule for port names (`ports.py`, from netops-contract's table in `netops-contract/`). |
| `frontend/` | SvelteKit single-page app (Svelte 5, TypeScript), built static and served by the backend. MapLibre GL for the map; Cytoscape.js with fcose for the graph views. `src/lib/graph/` is shared by the graph views, `hierarchy/`, `topo/`, and `logical/` are the three views; `layers.ts` works out each named network's slice. `static/themes/` is the copy of the shared themes ([Themes](#themes)). |
| `data/sample/` | Mock topologies. |
| `packaging/` | The Debian package: its spec (`nfpm.yaml`), the clean-container build, the service unit, account, directories, maintainer scripts, settings template, release keys, and the package tests. |
| `tools/release/` | The release tool, copied from vakr, with Sunstone's `release.toml`. |
| `tools/dev-instance/` | The dev instance's image, compose file, and nginx snippet. |
| `tools/md2html/` | The Markdown-to-HTML converter for the documentation site, copied from segl. |
| `scripts/build_docs.py` | Builds the documentation site with `tools/md2html`. |
| `docs/` | The documentation, published as the site. |
| `VERSION`, `CHANGELOG.md` | The one version everything takes, and each release's notes. |

## Testing

`make test` runs backend tests (pytest), ruff, ty, svelte-check, prettier, frontend unit tests (Vitest), the release tool's tests, and the tests of `scripts/build_docs.py`'s command line. CI runs it for every push to `main`. `make e2e` runs the Playwright tests against the real backend, in a container (below). `make package-test` builds three test releases signed with a throwaway key, one that fails to start, and two that must be refused, then installs, runs, updates, rolls back, and removes them in a container booted with systemd; and runs the daily timer's update against a stand-in for GitHub whose certificate only a test CA in `/etc/sunstone/ca.d` vouches for, as behind an inspecting proxy: the broken release rolls back and is not tried again, the hold keeps the next back, and lifting it installs it.

**The browser tests run in a container.** `scripts/e2e.py` builds the image of `scripts/e2e.Dockerfile` from the working tree, web UI included. It then runs `npx playwright test` in a container of it with no network but its own loopback (`--network=none`): the test servers and the browser are both inside. Other work on a host starts and stops containers, and each one changes the host's network. A browser on the host then ends the requests it has in flight (`net::ERR_NETWORK_CHANGED`), and tests fail at random. The container's network stays as it is. The run adds no network interface to the host either: the image build fetches everything before it copies the source, and it builds the web UI with no network.

- Arguments for `playwright test` go in `E2E_ARGS`: `make e2e E2E_ARGS="e2e/search.spec.ts --no-deps"`.
- After a failure, the traces are in `frontend/test-results`.
- Each run tags its image `sunstone-e2e:run-<process id>` and removes that tag at its end. `sunstone-e2e` stays, as the next build's cache. The next run removes a tag that a killed run left.
- `SUNSTONE_E2E_CONTAINER=0 make e2e` builds the UI and runs the tests on the host instead.

On the host, where Chromium's system libraries are missing, run the browser in the Playwright container and point the tests at it:

```console
$ docker run --rm --network host --init mcr.microsoft.com/playwright:v1.66.1-noble \
    /bin/sh -c "cd /tmp && npx -y playwright@1.66.1 run-server --port 3124 --host 127.0.0.1" &
$ SUNSTONE_E2E_CONTAINER=0 PW_WS_ENDPOINT=ws://127.0.0.1:3124/ make e2e
```

## Shared data

Two kinds of data in the backend package come from elsewhere. Neither changes by itself: copy it again when its source changes, then run `make test`.

- **Port names.** `backend/src/sunstone/netops-contract/interface-names.json` is netops-contract's `contract/interface-names.json`, copied byte for byte, with netops-contract's `LICENSE.md` (MIT) beside it. `ports.py` reads it once. `backend/tests/test_ports.py` runs every test vector in it whose forms are not marked proposed.
- **Place data.** A US site without coordinates is placed by its ZIP code, city, or state, from the US Census Bureau's 2025 gazetteer files, which the package carries, so no service is asked. `make places` downloads the gazetteer files from the Census Bureau again and rebuilds the table Sunstone reads. For a new year's files, change `YEAR` in `tools/gazetteer/gazetteer.py`, then run it.

## Themes

`frontend/static/themes/` holds the look that Sunstone, hirdir, and vakr share: the colors of the seven themes, one style for controls, and the theme menu. It is a copy of the `dist/shared/` folder of texas2step-themes, whole and unchanged. `SOURCE` in it names the version and the commit, and `SHA256SUMS` gives the sum of each file.

**Never edit the copy.** To change a color or add a theme, change texas2step-themes, build it, and copy the files again. With both repositories side by side:

```console
$ python3 ../texas2step-themes/copy.py --check frontend/static/themes    # what differs
$ python3 ../texas2step-themes/copy.py frontend/static/themes            # copy
$ make test
```

The menu takes its list from the files, so a new theme needs no change here.

- **Loading.** `src/app.html` loads the files in the page's head, before Sunstone's own styles, so Sunstone's rules win. `theme.js` puts the saved theme on `<html>` before anything is drawn. It keeps the choice in local storage as `sunstone.theme`, and Dark stands in for none. A wall opened by its link is held Dark there too.
- **Styles.** Use the theme's own names, such as `var(--ink)` on `var(--surface)`, and write no color out. The README of texas2step-themes lists each name and says which may carry words.
- **Code.** `window.theme` says which theme is shown, and `themechange` on `window` says that it changed. `src/lib/theme.svelte.ts` holds the colors that the map, the graphs, and the charts draw with, and gives each for the theme on the page.
- **Tests.** `src/lib/themes.test.ts` fails when a file differs from its sum, and when a color the page uses cannot be read on what is behind it in one of the themes: under 4.5 to 1 for text, or 3 to 1 for an edge. It also fails when a style names a variable that nothing sets. `src/lib/theme-colors.test.ts` checks the colors of `theme.svelte.ts` the same way, and that they can be told apart. `e2e/themes.spec.ts` tests the menu, the saved choice, the wall display, and the map and a graph after a change of theme, in a browser.

## Documentation site

`make docs` (`python3 scripts/build_docs.py`) renders every Markdown file in the repository to HTML in `_site/` with `tools/md2html`, copied from segl. Each page has an index of every page down the left, with the project name above it linking to the GitHub repository, and a GitHub link in its top bar. `README.md` becomes the home page and `.md` links become `.html` links. It fails, naming each one, on a broken link, anchor, or image, so `make test` runs it too.

`.github/workflows/pages.yml` builds the site the same way on every push to `main` and publishes it to GitHub Pages, at <https://robert-patrick-texas.github.io/sunstone/>. A broken link stops the deployment, and the last good site stays up. md2html's only dependencies are in its script's inline metadata, which `uv run` reads.

## Measuring speed

Open the app with `?perf` (for example http://127.0.0.1:8000/?perf) to show, in a corner: frames per second, the worst frame in the last second, the longest stretch the page was blocked, and timings of the heavy work (layouts, drawing, live updates, map updates). `make bench` runs the same measurements over scripted scenarios on the large sample (zooming the map, live updates, expanding every site in the hierarchy and topology views) and prints a table. It runs on the host and takes `PW_WS_ENDPOINT` as `make e2e` does there, and `BENCH_HEADED=1` to watch it in a browser window.

The Playwright container draws without a GPU, so its frame rates say little about real screens: run `make bench`, or open `?perf`, on the machines people will use. Measured in the container on the large sample, before and after this round of work:

| | Before | After |
|---|---|---|
| Page blocked laying out the topology view, every site expanded | 5.1 s | 1.5 s (layout runs in a worker) |
| Page blocked expanding every site in the hierarchy | 1.8 s | 0.9 s |
| Live update, fetch to screen | 0.8–1.5 s | 30–50 ms |
| Problems for each update | 40–190 ms in every browser | 20–50 ms to fetch, worked out once on the server |
| First load of the day's events | 5.8 s | 0.2 s |
| Server time per viewer per update | about 0.35 s | none beyond sending a cached copy |
