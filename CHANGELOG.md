# Changelog

Release notes, newest first. `tools/release` takes each release's notes from
its section here, and from the sections of any versions since the last
release that were never released on their own. From 0.13.0, each section
starts with a short summary, then New, Changed, Fixed, and Additional Notes
(only those with something in them), then the Lines of Code and Versions
tables ([Releasing](docs/RELEASING.md)).

## 0.18.0

The list of problems starts with the causes, and each problem says since when
and who has it. The header takes one row, so the map and the lists get more
room. The details of a link and of a site start with their state, their load,
and whom to call.

### New

- Each problem says since when it lasts and who has it. A problem that has
  only just started says "Just began". Where the history does not reach back
  far enough, the page says so ("For more than 24 h").
- A site names what is down or degraded there and since when, the networks in
  trouble there, and planned work that is open. It lists its circuits with
  their state and load, and its devices, worst first. A site with more than
  30 devices shows the ones in trouble, then one line for each role.
- A link shows planned work beside its state.
- A device that still answers although every documented path to it is down
  says so.
- The header has a More menu: Maintenance, On call, Copy link, Wall display,
  the time zone, and the shortcuts.
- The lists have a close button.
- `GET /api/problems` answers `began` and `just_began` for each problem,
  `history_since`, and `wrong`: since when each device and link is in
  trouble.

### Changed

- Problems come before the networks and resources that they affect. Those are
  two lines at the end of the list, and each opens.
- The header is one row in a window 1240 pixels wide or more. A time zone
  other than the master zone shows in it.
- The details of a problem start with since when, the buttons, the state of
  the device, and whom to call. The details of a link start with its state,
  its load each way, and its 24 hours; its ends and the rest follow. Parts
  that are read less often are lines that open. Nothing left the page.
- The tabs of the list stay in sight while the list scrolls.
- The counts of sites, devices, and links stand under the legend.
- The name of a slide on the wall display stands in its bar.
- Every component and dependency is at its newest release, but TypeScript.
  New since 0.17.0: SvelteKit 3.7.0 and Vite 8.4.6, and for the tests
  httpx2 2.18.2.

### Fixed

- On the wall display, nothing covers a state or the clock any more.
- The counts in the header no longer shrink to ":" in a window 1366 pixels
  wide.
- An incident on a busy link that goes down and comes back keeps its start.
- The key of a graph gives the time of a last value that is not current.

### Additional Notes

- There is nothing to do before the upgrade: no setting is new, and state
  saved by 0.17.0 loads as it is. 0.17.0 also starts on state that this
  version saved.
- The live state is still simulated.
- Not tested: Firefox, Safari, touch, and a screen reader.
- TypeScript is held at 6.0.3. 7.1.2 still fails: openapi-typescript 7.13.0,
  its newest version, needs the compiler API that 7 no longer has, and
  svelte-check 4.8.2 checks Svelte files under 7 only through a content
  mapper.

### Lines of Code

| Area | Files | Code | Comments | Blank |
|---|--:|--:|--:|--:|
| Backend | 41 | 13,343 | 5,200 | 3,010 |
| Backend tests | 31 | 9,820 | 446 | 1,450 |
| Web UI tests | 50 | 6,449 | 164 | 618 |
| Browser tests and benchmarks | 25 | 3,000 | 231 | 293 |
| Web UI | 121 | 22,866 | 4,913 | 1,383 |
| Packaging and CI | 15 | 784 | 240 | 94 |
| Tools | 36 | 2,903 | 2,625 | 1,332 |
| Documentation | 9 | 2,363 | 0 | 381 |
| **Total** | **328** | **61,528** | **13,819** | **8,561** |

Counted with cloc 2.06 over the files in the repository that are Sunstone's own. No dependencies or external components are included: nothing vendored or brought in from elsewhere, such as npm or Python packages or the build images, and no generated files (lockfiles, the OpenAPI schema and the types made from it, the build pins, the sample topologies, and the place data).

### Versions

| Component | Old (0.17.0) | New (0.18.0) |
|---|---|---|
| Sunstone | 0.17.0 | **0.18.0** |
| Python | 3.15.3 | 3.15.3 |
| FastAPI | 0.168.4 | 0.168.4 |
| Starlette | 1.11.2 | 1.11.2 |
| Pydantic | 2.14.4 | 2.14.4 |
| Uvicorn | 0.58.0 | 0.58.0 |
| PyYAML | 6.0.5 | 6.0.5 |
| Node.js (builds the web UI) | 26.15.1 | 26.15.1 |
| Svelte | 5.63.0 | 5.63.0 |
| SvelteKit | 3.6.0 | **3.7.0** |
| Vite | 8.4.5 | **8.4.6** |
| TypeScript | 6.0.3 | 6.0.3 |
| MapLibre GL JS | 6.23.1 | 6.23.1 |
| Cytoscape.js | 3.35.1 | 3.35.1 |
| pytest | 9.2.0 | 9.2.0 |
| Ruff | 0.17.8 | 0.17.8 |
| ty | 1.5.0 | 1.5.0 |
| Vitest | 5.1.2 | 5.1.2 |
| Playwright | 1.66.1 | 1.66.1 |
| uv (package build) | 0.14.0 | 0.14.0 |
| nfpm (package build) | 2.49.2 | 2.49.2 |
| Ubuntu (package target) | 26.04 | 26.04 |

## 0.17.0

Sunstone has seven themes and a menu to choose one. They are the same themes
that hirdir and vakr take, so the three tools look alike. Sunstone stays Dark
until you choose another. Every view shows the same things in the same places
in each theme, and the handover and an incident print again.

### New

- A theme menu in the header, the palette button: Light, Dark, America,
  Energy, Federal, Military, Texas, or Match system, which follows your
  device. The key `t` opens it too, and so does "Theme menu" in search.
- Your browser remembers the theme, in its local storage only. There is no
  cookie, the server never sees it, and a link does not carry it. Where the
  browser blocks its storage, there is no menu, no key, and no command, as no
  choice could be kept.
- The map has a light style for the light themes, from the same service as
  the dark one. A browser needs to reach no other address.

### Changed

- The header, buttons, lists, forms, and messages take one style, shared with
  hirdir and vakr. The colors of the map, the graphs, and the charts come
  from the theme, checked for color blindness in each.
- The wall display stays Dark whatever theme the browser has saved.
- With live state, a transport's details say how many of its circuits are
  down, and the lists of tunnels and members say which are.
- The title of a link names its two ends.
- The server refuses a cover by the person who is on call already for all of
  that time, and the form says why.
- The server sends the theme files with `Cache-Control: no-cache`, so after
  an upgrade a browser never mixes old and new ones.
- Every component and dependency is at its newest release, but TypeScript.
  New since 0.16.1: FastAPI 0.168.4, SvelteKit 3.6.0, Vite 8.4.5, and
  MapLibre 6.23.1; and for the build, adapter-static 4.0.2,
  vite-plugin-svelte 7.4.0, and svelte-check 4.8.2.

### Fixed

- The shift handover and an incident print again. Each hid the other on
  paper, so both printed as an empty page.
- The menu of saved layouts and the search results stay inside a window 1366
  pixels wide with live state on.
- The count beside "Networks" matches the rows under it.
- "High" and "New" stand apart from the name beside them.
- A count of one reads "1 site" and "1 link down".

### Additional Notes

- There is nothing to do before the upgrade: no setting is new, and state
  saved by 0.16.1 loads as it is.
- The theme files in `frontend/static/themes` are a copy from
  texas2step-themes. Development, "Themes", says how to renew them.
- The key `t` had no meaning before.
- In a window about 1400 pixels wide, the header can take a second row where
  it just fitted on one before: the menu's button is 40 pixels wide with its
  gap.
- Not tested: Firefox, Safari, and a printer. The browser tests run in
  Chromium, and read the printed page as Chromium lays it out.
- TypeScript is held at 6.0.3. 7.1.2 still fails: openapi-typescript 7.13.0,
  its newest version, needs the compiler API that 7 no longer has, and
  svelte-check 4.8.2 checks Svelte files under 7 only through a content
  mapper.

### Lines of Code

| Area | Files | Code | Comments | Blank |
|---|--:|--:|--:|--:|
| Backend | 41 | 13,186 | 5,099 | 2,964 |
| Backend tests | 31 | 9,570 | 417 | 1,415 |
| Web UI tests | 47 | 6,078 | 158 | 583 |
| Browser tests and benchmarks | 24 | 2,569 | 201 | 276 |
| Web UI | 107 | 21,322 | 4,626 | 1,276 |
| Packaging and CI | 15 | 784 | 240 | 94 |
| Tools | 36 | 2,903 | 2,625 | 1,332 |
| Documentation | 9 | 2,260 | 0 | 366 |
| **Total** | **310** | **58,672** | **13,366** | **8,306** |

Counted with cloc 2.06 over the files in the repository that are Sunstone's own. No dependencies or external components are included: nothing vendored or brought in from elsewhere, such as npm or Python packages or the build images, and no generated files (lockfiles, the OpenAPI schema and the types made from it, the build pins, the sample topologies, and the place data).

### Versions

| Component | Old (0.16.1) | New (0.17.0) |
|---|---|---|
| Sunstone | 0.16.1 | **0.17.0** |
| Python | 3.15.3 | 3.15.3 |
| FastAPI | 0.168.3 | **0.168.4** |
| Starlette | 1.11.2 | 1.11.2 |
| Pydantic | 2.14.4 | 2.14.4 |
| Uvicorn | 0.58.0 | 0.58.0 |
| PyYAML | 6.0.5 | 6.0.5 |
| Node.js (builds the web UI) | 26.15.1 | 26.15.1 |
| Svelte | 5.63.0 | 5.63.0 |
| SvelteKit | 3.5.3 | **3.6.0** |
| Vite | 8.4.4 | **8.4.5** |
| TypeScript | 6.0.3 | 6.0.3 |
| MapLibre GL JS | 6.23.0 | **6.23.1** |
| Cytoscape.js | 3.35.1 | 3.35.1 |
| pytest | 9.2.0 | 9.2.0 |
| Ruff | 0.17.8 | 0.17.8 |
| ty | 1.5.0 | 1.5.0 |
| Vitest | 5.1.2 | 5.1.2 |
| Playwright | 1.66.1 | 1.66.1 |
| uv (package build) | 0.14.0 | 0.14.0 |
| nfpm (package build) | 2.49.2 | 2.49.2 |
| Ubuntu (package target) | 26.04 | 26.04 |

## 0.16.1

Sunstone takes Svelte 5.63.0, the newest. The web UI no longer uses the two
forms of markup that Svelte deprecates since 5.62.0. Nothing changes on the
page.

### Changed

- Svelte 5.63.0. Svelte 5.62.0 and later mark the `class:` directive and the
  `{@const}` tag as deprecated, and the check fails on the warnings. Each
  `class:` moved to the `class` attribute, and each `{@const}` to a
  declaration tag with `$derived`. The browser tests pass, and a view by view
  comparison with 0.16.0 found the same pages.
- Every other component and dependency is still at its newest release, but
  TypeScript.

### Additional Notes

- TypeScript is held at 6.0.3. 7.1.2 still fails: openapi-typescript 7.13.0,
  its newest version, needs the compiler API that 7 no longer has.

### Lines of Code

| Area | Files | Code | Comments | Blank |
|---|--:|--:|--:|--:|
| Backend | 41 | 13,158 | 5,093 | 2,959 |
| Backend tests | 31 | 9,513 | 413 | 1,409 |
| Web UI tests | 38 | 5,358 | 101 | 503 |
| Browser tests and benchmarks | 23 | 2,304 | 179 | 248 |
| Web UI | 105 | 21,440 | 4,500 | 1,245 |
| Packaging and CI | 15 | 784 | 240 | 94 |
| Tools | 36 | 2,901 | 2,624 | 1,332 |
| Documentation | 9 | 2,135 | 0 | 341 |
| **Total** | **298** | **57,593** | **13,150** | **8,131** |

Counted with cloc 2.06 over the files in the repository that are Sunstone's own. No dependencies or external components are included: nothing vendored or brought in from elsewhere, such as npm or Python packages or the build images, and no generated files (lockfiles, the OpenAPI schema and the types made from it, the build pins, the sample topologies, and the place data).

### Versions

| Component | Old (0.16.0) | New (0.16.1) |
|---|---|---|
| Sunstone | 0.16.0 | **0.16.1** |
| Python | 3.15.3 | 3.15.3 |
| FastAPI | 0.168.3 | 0.168.3 |
| Starlette | 1.11.2 | 1.11.2 |
| Pydantic | 2.14.4 | 2.14.4 |
| Uvicorn | 0.58.0 | 0.58.0 |
| PyYAML | 6.0.5 | 6.0.5 |
| Node.js (builds the web UI) | 26.15.1 | 26.15.1 |
| Svelte | 5.61.1 | **5.63.0** |
| SvelteKit | 3.5.3 | 3.5.3 |
| Vite | 8.4.4 | 8.4.4 |
| TypeScript | 6.0.3 | 6.0.3 |
| MapLibre GL JS | 6.23.0 | 6.23.0 |
| Cytoscape.js | 3.35.1 | 3.35.1 |
| pytest | 9.2.0 | 9.2.0 |
| Ruff | 0.17.8 | 0.17.8 |
| ty | 1.5.0 | 1.5.0 |
| Vitest | 5.1.2 | 5.1.2 |
| Playwright | 1.66.1 | 1.66.1 |
| uv (package build) | 0.14.0 | 0.14.0 |
| nfpm (package build) | 2.49.2 | 2.49.2 |
| Ubuntu (package target) | 26.04 | 26.04 |

## 0.16.0

Sunstone now reads hirdir's bundle: `sunstone import` writes the part of the
topology that comes from hirdir, beside Sunstone's own part. Records take
hirdir's HID as their key, so what people save about a record stays with it
when hirdir renames or replaces it. A device's model takes hirdir's field
names. Read Additional Notes before you upgrade: every link id changes form,
and `platform` now means the operating system family.

### New

- `sunstone import BUNDLE` reads a bundle from hirdir, any full bundle of
  netops-contract 1.x. It writes the topology's generated part,
  `NAME.source.yaml`, beside the topology file `NAME.yaml`: regions, sites
  with a code, their locations, devices, carrier networks as transports, and
  each circuit as WAN links. It loads the new part with Sunstone's own part
  first, and writes it only if it loads. It prints each record it leaves out
  or keeps, and why. The server takes the new part at its next start.
  Installing, "From hirdir", has the steps.
- A circuit between two devices joins only the main device of each side,
  and the import names each other device it leaves off. A circuit with no
  port speed and no rate is drawn at 1000 Mb/s: the import names each one,
  and `sunstone check` warns "No speed in hirdir: drawn at 1000 Mb/s".
- Each file the import writes takes the topology file's group and mode, so
  the service can read it whatever the umask of the person who imports.
  Without a topology file, it takes group `sunstone` and mode 0640, as the
  package installs one. A file the import cannot write is named, with why.
- The loader joins the two parts. The topology file holds Sunstone's own
  records, such as cables and LAN links, and names hirdir's records without
  defining them again. A record in both parts is refused by name. Without a
  topology file, the generated part is the whole network.
- Records take hirdir's HID: `hid` on regions, sites, locations, devices,
  and transports; a device's `site_hid`; a circuit's `circuit_hid` and
  `carrier_hid`, and each other carrier's `carrier_hid`. The loader refuses
  an HID on two records, and a `site_hid` that is not the HID of the
  device's site.
- What people save follows a record's HID: overrides and rules, maintenance,
  acknowledgements and pages, fixes and expected findings, incidents, and
  saved layouts. A device renamed in hirdir keeps all of it. A device's
  `replaces` lists the HIDs of the hardware it took the place of, and what
  was saved about that hardware moves to it.
- The first import beside a topology file with devices and sites written by
  hand proposes a match for each, by name, host name, FQDN, address, or site
  code, in `NAME.matches.yaml`. A match that is not unique is named, and not
  proposed. Once a person confirms the file, what was saved under each
  hand-written name follows its match. Until then, `sunstone check` and each
  import say that the matches wait.
- A device that hirdir watches by ping alone takes `ping_only: true`. It
  counts as usual and gives no port readings, so the page shows its links as
  "Not monitored", not "No recent data".
- `sunstone check` warns when hirdir shows times in another zone than
  Sunstone. The API's topology says where its generated part came from, in
  `bundle`.

### Changed

- A device's and an external node's `platform` held the model. They now
  take hirdir's three fields: `pid`, the maker's product ID (`C9300-48P`);
  `model_name`, the model's name for people (`Catalyst 9300`); and
  `platform`, the operating system family (`cisco_ios`), as hirdir, NetBox,
  and Nautobot name it. `sunstone import` copies all three from hirdir.
  Details show Model, PID, and Platform, and rules, locks, and search take
  each. In discovery, a neighbor's model as CDP gives it is `pid`, and the
  simulator takes a device with `platform: cisco_nxos` as NX-OS.
- A link's id is made of each end's device key, its HID or else its name,
  and its port in the one form used to compare ports:
  `r1:Te1/0/1--r2:Te1/0/49` is now
  `r1:tengigabitethernet1/0/1--r2:tengigabitethernet1/0/49`. A device's
  problem ids use its key.
- A circuit's rates have no side (netops-contract's D-19): `down_mbps` is
  what the interface at each end receives, and `up_mbps` what it sends. A
  link's details show them as "500M down, 100M up · port 1G".
- A lock of a device's site moves its `site_hid` with it.
- The package puts the sample network in place only where no generated part
  (`topology.source.yaml`) is, on an upgrade too.
- A topology that `sunstone check`, `sunstone import`, or the server
  refuses names each problem on a line of its own, without a copy of the
  input or a web link.
- Every component and dependency is at its newest release, but TypeScript
  and Svelte: Python 3.15.3, FastAPI 0.168.3, Uvicorn 0.58.0, PyYAML 6.0.5,
  SvelteKit 3.5.3, Vite 8.4.4, MapLibre 6.23.0, and Playwright 1.66.1;
  ruff 0.17.8 and ty 1.5.0; Node.js 26.15.1; and in the package build,
  uv 0.14.0 and nfpm 2.49.2.

### Additional Notes

- State saved by 0.15.0 loads as it is. Keys and link ids from before move
  when they are read, also on a link that only an accepted fix documents,
  and each file takes the new form at its next save. An incident's kept
  timeline follows too. A page link copied before keeps its place, but drops
  its link selections.
- A saved handover stays as it was at its shift change. An expected mark on
  a discovery finding that names a device, such as one not seen, is lost
  when hirdir renames the device.
- Before you upgrade, move each `platform` in your topology file to `pid`
  or `model_name`, on devices and external nodes. Nothing converts it, and
  Sunstone would read the old value as an operating system family.
- A rule or a lock on `platform` made before is not converted either: it
  now tests or keeps the operating system family. Withdraw it, and make it
  again on `pid` or `model_name`.
- Groups and operators are not imported yet (SI-06, SI-07). A device's role
  comes from hirdir's function by a table in the code, until SI-04 puts it
  in the settings.
- TypeScript is held at 6.0.3. 7.1.2 failed: svelte-check 4.8.1 checks
  Svelte files under TypeScript 7 only through a content mapper, and
  openapi-typescript 7.13.0 stops, since it needs the compiler API that 7
  no longer has.
- Svelte is held at 5.61.1. 5.62.0 and 5.63.0 mark the `class:` directive
  as deprecated, and the check fails on the warnings. The fix is to move
  each `class:` to the `class` attribute.

### Lines of Code

| Area | Files | Code | Comments | Blank |
|---|--:|--:|--:|--:|
| Backend | 41 | 13,158 | 5,093 | 2,959 |
| Backend tests | 31 | 9,513 | 413 | 1,409 |
| Web UI tests | 38 | 5,358 | 101 | 503 |
| Browser tests and benchmarks | 23 | 2,304 | 179 | 248 |
| Web UI | 105 | 21,403 | 4,496 | 1,242 |
| Packaging and CI | 15 | 784 | 240 | 94 |
| Tools | 36 | 2,901 | 2,624 | 1,332 |
| Documentation | 9 | 2,079 | 0 | 328 |
| **Total** | **298** | **57,500** | **13,146** | **8,115** |

Counted with cloc 2.06 over the files in the repository that are Sunstone's own. No dependencies or external components are included: nothing vendored or brought in from elsewhere, such as npm or Python packages or the build images, and no generated files (lockfiles, the OpenAPI schema and the types made from it, the build pins, the sample topologies, and the place data).

### Versions

| Component | Old (0.15.0) | New (0.16.0) |
|---|---|---|
| Sunstone | 0.15.0 | **0.16.0** |
| Python | 3.15.3 | 3.15.3 |
| FastAPI | 0.168.1 | **0.168.3** |
| Starlette | 1.10.0 | **1.11.2** |
| Pydantic | 2.14.4 | 2.14.4 |
| Uvicorn | 0.58.0 | 0.58.0 |
| PyYAML | 6.0.5 | 6.0.5 |
| Node.js (builds the web UI) | 26.15.0 | **26.15.1** |
| Svelte | 5.61.1 | 5.61.1 |
| SvelteKit | 3.5.3 | 3.5.3 |
| Vite | 8.4.4 | 8.4.4 |
| TypeScript | 6.0.3 | 6.0.3 |
| MapLibre GL JS | 6.22.0 | **6.23.0** |
| Cytoscape.js | 3.35.1 | 3.35.1 |
| pytest | 9.2.0 | 9.2.0 |
| Ruff | 0.17.7 | **0.17.8** |
| ty | 1.4.0 | **1.5.0** |
| Vitest | 5.1.2 | 5.1.2 |
| Playwright | 1.66.0 | **1.66.1** |
| uv (package build) | 0.13.16 | **0.14.0** |
| nfpm (package build) | 2.49.2 | 2.49.2 |
| Ubuntu (package target) | 26.04 | 26.04 |

## 0.15.0

Sunstone now uses the same field names as hirdir and vakr for sites,
devices, and circuits, and compares port names by their one shared rule. The
old names are gone, and nothing saved is converted: read Additional Notes
before you upgrade. A site no longer needs coordinates: Sunstone places a US
site by its address, and can look a position up online.

### New

- A site takes its address, in hirdir's fields: `address1`, `address2`,
  `city`, `state`, `postal_code`, and `country`. Quote a ZIP code in YAML
  (`'02134'`): the loader refuses a number.
- A site's coordinates are optional. A US site without them gets an
  approximate position from its ZIP code, else its city and state, else its
  state. The data are the US Census Bureau's 2025 gazetteer files, which the
  package carries, so no service is asked. In the API, each site has a
  `position`: `latitude`, `longitude`, `source` (`coordinates`,
  `postal_code`, `city`, or `state`), and `detail`, such as `75201`,
  `Austin, TX`, or `TX`.
- The map puts a site with no position on a small ring in the middle of the
  others, with a dashed ring holding a question mark, as large as the
  largest site's marker, in a color no status uses, and the label "Needs
  location". The legend counts them. A site's details say where
  its position came from ("Approximate: from ZIP 75201", "Approximate: from
  Austin, TX"), or "Needs location".
- In the layered sample, four branches give an address in place of
  coordinates: Baton Rouge a ZIP code, New Orleans a city and state, Little
  Rock a state, and Tulsa a street address. A new branch, Annex, gives
  neither, so the map shows it as needing a location.
- **Find position…**, in a site's details, looks the site's address up
  online. **Use** on a match locks the site's latitude and longitude to it,
  as two overrides made in one request, with a note that names the service,
  so a site with no coordinates takes both. Two services can do it,
  both off by default: the US Census Bureau's geocoder, for US addresses
  with a street (`census = true`), and a Nominatim server, for any country
  (`nominatim = "https://..."`, a `/` at its end dropped), under
  `[geocoding]` in `/etc/sunstone/config.toml`. Sunstone's server asks them, never the
  browser, through self-update's proxy and trusted CAs. Matches from
  Nominatim show OpenStreetMap's credit. `GET /api/geocoding` says which
  services are on, and `POST /api/geocoding` finds positions for an address.
- A device takes `hostname` and `fqdn`. Discovery matches a neighbor's name
  against each device's name, host name, and FQDN, ignoring case. Then it
  matches the name's short form (no domain, no NX-OS serial) against those,
  and against the short form of each device's host name and FQDN. A short
  form that two devices share matches neither. Search finds a device by either. The discovery
  simulator sends a device's FQDN where it adds a domain. In the layered
  sample, the data centers' WAN routers have both.
- A circuit takes hirdir's other fields: `circuit_type`, such as `internet`
  or `mpls`; `carriers`, the carriers besides the primary one, each with its
  `carrier`, `role` (`local_exchange`, `cross_connect`, `last_mile`, or
  `other`), `side` (`a` or `z`), and `carrier_circuit_id`; and its
  rates in Mb/s, `port_mbps`, `down_mbps` (toward the A side), and `up_mbps`
  (toward the Z side). A link's details show them as Circuit type, Other
  carriers, and Rates. In the layered sample, JAX-INET-01, MIA-INET-01, and
  MCO-MPLS-01 have a type and rates.
- A carrier failing, in a "what if" or a shared risk, takes every circuit
  it is on: as the primary carrier, or in a circuit's `carriers`. A
  circuit's details offer "What if X fails?" for each of its carriers. In
  the layered sample, Pecos Bell now takes Mesa's branch circuits, and is
  a shared risk of corp, grey, and blue2 beside Mesa. On-call routes and
  carriers' contacts stay on the primary carrier.
- `POST /api/overrides` also takes a list of overrides of one target. It
  checks them together and makes all of them or none.
- A city the Census Bureau names with "City" after it, such as Boise City,
  is found by its plain name too (Boise), unless a place in its state has
  that name.
- Search finds a link by each of its IDs: its cable ID, its circuit's CID
  and the carrier's, and the IDs of its other carriers. It also finds a link
  by any of its carriers.

### Changed

- The fields below have new names. The loader refuses each old name as an
  unknown key, and `sunstone check` names it. Old to new:
  - Site: `lat` to `latitude`, and `lon` to `longitude`. A site gives both
    or neither.
  - Circuit: `provider` to `carrier`, and `circuit_id` to
    `carrier_circuit_id`.
  - Link: `enterprise_cid` to `enterprise_circuit_id` in its `circuit`, or
    to `cable_id` on our own cable.
  - Port channel, tunnel, and fabric: `enterprise_cid` to `enterprise_id`.
  - Transport: `provider` to `carrier`.
  - On-call directory: `carriers[].provider` to `carriers[].carrier`, and a
    route's `providers` to `carriers`.
  - Saved handovers: `oncall.carriers[].provider` to
    `oncall.carriers[].carrier`.
  - Saved fixes, in `changes.json` and in each saved handover's `changes`:
    the fields of each link in `fix.before` and `fix.after`, as above.
  - A lock, in an override or a rule: a site's `lat` and `lon` to `latitude`
    and `longitude`; a cable's `enterprise_cid` to `cable_id`; a port
    channel's, tunnel's, or fabric's `enterprise_cid` to `enterprise_id`; a
    transport's `provider` to `carrier`. A circuit's `enterprise_cid` has
    no lock now.
  - API: a failure `{kind: provider}` in `POST /api/impact` to
    `{kind: carrier}`, and the item kind `provider` in `GET /api/risks` to
    `carrier`.
  - The page's address: `fail=provider:NAME` to `fail=carrier:NAME`.
- Each ID is one value. The `{a: ..., z: ...}` form is gone, and so is the
  rule that kept a single value into a shared transport for the A side
  alone. An ID for one side goes in the circuit's `carriers`, with its
  `side`. In the layered sample, AUS-SAT-01 now has
  `carrier_circuit_id: ME-502327`, with Pecos Bell at side `a` and Gulf
  Coast Bell at side `z` in `carriers`, each with its own ID. Its Z side's
  ID, SAT-AUS-01, is gone.
- In the layered sample, Mesa's branch circuits list Pecos Bell, the local
  exchange carrier, in `carriers` at side `a`, with its own ID. Before, its
  ID was written into Mesa's: `ME-940775 / Pecos Bell 12/KXFU/965547` is
  now `carrier_circuit_id: ME-940775`, with Pecos Bell's `12/KXFU/965547`.
  The simulated network is the same.
- A resource's `circuits` names each circuit by its `enterprise_circuit_id`.
  A cable's ID no longer names a member.
- The loader refuses two devices that share a name, host name, or FQDN,
  ignoring case. One device may repeat its own.
- Ports are compared by one rule, the one hirdir and vakr use: spaces taken
  out, lower case, and a short form written in full from netops-contract's
  table. The package carries the table, `interface-names.json`, with
  netops-contract's licence beside it. Discovery, fixes, overrides, and
  the server's live state (problems and status) use the rule, so a problem
  now matches a reading for `Gi1/0/1` to a link end written
  `GigabitEthernet1/0/1`. So does the loader: one port written two ways on
  a device is an error, as two links on one port are. Some forms match for
  the first time, such as `Tu1` and `Tunnel1`. A form the table marks as
  proposed is not used yet (netops-contract's D-08), so `Et1/1` and
  `Ethernet1/1`, and `HundredGigabitEthernet` and `HundredGigE`, still do
  not compare equal.
- Every component and dependency is at its newest release, but TypeScript:
  Python 3.15.3, FastAPI 0.168.1, Uvicorn 0.58.0, PyYAML 6.0.5, Svelte
  5.61.1, SvelteKit 3.5.3, and Vite 8.4.4; ty 1.4.0; and in the package
  build, uv 0.13.16 and nfpm 2.49.2.

### Fixed

- After an override or a rule changes, a finding seen earlier in the day
  comes back to the Discovery list within seconds. Before, it dropped off
  while the server worked out discovery's history again, and came back only
  when the page next read discovery, up to 5 minutes later. Now the page
  reads discovery again while `GET /api/discovery` gives
  `history_complete: false`.
- The browser test of how networks stand with live state passes at any hour.
  Before, it expected some network to need attention, and failed at quiet
  moments of the simulated day, when every network is operational.
- The browser test of what fixing a problem brings back counts only the lost
  links the topology has, as the page does. Before, it could choose a
  problem whose list showed other networks, and fail at some hours.

### Additional Notes

- Updating from 0.14.0 takes steps by hand. 0.15.0 refuses the old names,
  and 0.14.0 the new ones, so `sunstone self-update` and the daily timer
  install 0.15.0, fail its check, and roll back; the timer then leaves
  0.15.0 out until a newer release comes. Instead:
  - Copy `/etc/sunstone` and `/var/lib/sunstone/state` somewhere safe, and
    stop the service: `sudo systemctl stop sunstone`.
  - Download, check, and install the package as Installing says. The service
    stays stopped.
  - Rename the fields above in `/etc/sunstone/topology.yaml` and
    `oncall.yaml`. If they still hold the small sample, copy the new one
    over them:
    `sudo cp /opt/sunstone/share/samples/small.yaml /etc/sunstone/topology.yaml`,
    and `small.oncall.yaml` to `oncall.yaml`.
  - In `/var/lib/sunstone/state`, rename the old fields in `changes.json`,
    the fixes accepted, and in `handovers.json`: each saved handover's
    `oncall.carriers`, and the links of the fixes it lists. Both files keep
    those links in `fix.before` and `fix.after`. 0.14.0 saved each ID there
    as `{"a": ..., "z": ...}`: write it as one value, as in the topology. Or
    move a file aside to start it again empty.
  - Run `sudo sunstone check` until it says `ok`, then
    `sudo systemctl start sunstone`.
  - In the Overrides tab, an override or a rule that locks an old field
    shows as not applied, with the reason "No field lat", say. Withdraw it,
    and make it again under the new name. A lock of a circuit's
    `enterprise_cid` has no new field: withdraw it, and change the ID in the
    topology.
- netops-contract's D-05 says that Sunstone reads the old names for one
  release. This release reads none: the names change at once.
- The approximate positions come from the US Census Bureau's 2025 gazetteer
  files, which are public domain. The port-name table is netops-contract's,
  under the MIT License.
- TypeScript is held at 6.0.3. SvelteKit 3.5.3 and svelte-check 4.8.1 take
  TypeScript 6, or 7.1 and later, and 7.1 is only a release candidate. The
  newest release, 7.0.2, failed in 0.14.0 and was not tried again.

### Lines of Code

| Area | Files | Code | Comments | Blank |
|---|--:|--:|--:|--:|
| Backend | 39 | 12,161 | 4,709 | 2,736 |
| Backend tests | 29 | 8,017 | 383 | 1,253 |
| Web UI tests | 38 | 5,340 | 101 | 502 |
| Browser tests and benchmarks | 23 | 2,297 | 178 | 248 |
| Web UI | 105 | 21,371 | 4,492 | 1,243 |
| Packaging and CI | 15 | 758 | 236 | 93 |
| Tools | 36 | 2,901 | 2,624 | 1,332 |
| Documentation | 9 | 1,853 | 0 | 305 |
| **Total** | **294** | **54,698** | **12,723** | **7,712** |

Counted with cloc 2.06 over the files in the repository that are Sunstone's own. No dependencies or external components are included: nothing vendored or brought in from elsewhere, such as npm or Python packages or the build images, and no generated files (lockfiles, the OpenAPI schema and the types made from it, the build pins, the sample topologies, and the place data).

### Versions

| Component | Old (0.14.0) | New (0.15.0) |
|---|---|---|
| Sunstone | 0.14.0 | **0.15.0** |
| Python | 3.15.2 | **3.15.3** |
| FastAPI | 0.167.0 | **0.168.1** |
| Starlette | 1.10.0 | 1.10.0 |
| Pydantic | 2.14.4 | 2.14.4 |
| Uvicorn | 0.56.0 | **0.58.0** |
| PyYAML | 6.0.4 | **6.0.5** |
| Node.js (builds the web UI) | 26.15.0 | 26.15.0 |
| Svelte | 5.60.2 | **5.61.1** |
| SvelteKit | 3.5.2 | **3.5.3** |
| Vite | 8.4.2 | **8.4.4** |
| TypeScript | 6.0.3 | 6.0.3 |
| MapLibre GL JS | 6.22.0 | 6.22.0 |
| Cytoscape.js | 3.35.1 | 3.35.1 |
| pytest | 9.2.0 | 9.2.0 |
| Ruff | 0.17.7 | 0.17.7 |
| ty | 1.3.0 | **1.4.0** |
| Vitest | 5.1.2 | 5.1.2 |
| Playwright | 1.66.0 | 1.66.0 |
| uv (package build) | 0.13.14 | **0.13.16** |
| nfpm (package build) | 2.49.1 | **2.49.2** |
| Ubuntu (package target) | 26.04 | 26.04 |

## 0.14.0

Every time Sunstone shows is now in one master time zone, the same for
everybody: the `time_zone` setting, America/New_York unless it is set, as
in hirdir. A site's own zone gives its local time, and the view can show
times in a site's zone, to check its business hours. Every component and
dependency is at its newest release, but TypeScript.

### New

- The `time_zone` setting in `/etc/sunstone/config.toml`, and
  `--time-zone` on `sunstone serve` and `sunstone check`: the master zone,
  an IANA name such as `America/Chicago`. hirdir's setting has the same
  name and default. Sunstone refuses a name that is not an IANA zone, such
  as `localtime`. `GET /api/time-zone` gives the master zone.
- Every time the page shows is in the master zone, on the 24-hour clock,
  never in the browser's own zone. Graphs, the timeline, the wall display,
  and the reports name the zone.
- A zone menu in the header shows times in the selected site's zone, or in
  another zone the sites use, and takes the accent color while it does. The
  page's address carries the choice (`zone=America/Chicago`), so a shared
  link shows the same times. A new visit starts on the master zone.
- A site takes its own `time_zone`. Its panel, and the panel of each of its
  devices, show the local time there. Each sample site has its city's zone.
- A time typed into a form is read in the zone shown, and that zone is
  named beside the field: maintenance windows, on-call covers, and the end
  of an override or a rule.

### Changed

- On-call rotations and shift changes take `time_zone`. The old name,
  `timezone`, is still read in this release; giving both is an error. One
  that names no zone now changes in the master zone, not in UTC. With the
  default zone, its turns and shift changes move 4 or 5 hours at the
  upgrade. To keep them where they are, write `timezone: UTC` into the
  on-call file before you upgrade.
- The handover and incident messages are written in the master zone, not
  in the shifts' zone, and name it. Where a span crosses a change to or
  from summer time, each time in them names its own zone, so the hour that
  comes twice is clear. The handover's subject line names the zone too. A
  saved handover shows in today's master zone.
- In the API, `timezone` on a handover and on the list of handovers is now
  `time_zone`. On a handover it is the master zone, which its message is
  in. On the list, it is the zone the shifts change in.
- The server turns each time posted to it, and each `at` asked for, into
  UTC. It keeps and sends every time in UTC. An override or a rule whose
  end has no offset is refused with 422; before, the server failed with
  500.
- An override or a rule set to last "Until…" with no date and time is
  refused. Before, it lasted for ever.
- The header's "as of" time reads `14:05`, without seconds.
- Node.js 26.15.0 builds the web UI, from 26.14.0; building from source
  needs it now. Every other component and dependency is at its newest
  release, but TypeScript: FastAPI 0.167.0, Uvicorn 0.56.0, SvelteKit
  3.5.2, Vite 8.4.2, MapLibre GL JS 6.22.0, and Cytoscape.js 3.35.1; Ruff
  0.17.7, ty 1.3.0, and Playwright 1.66.0; and in the package build, uv
  0.13.14, nfpm 2.49.1, and Go 1.27.5.
- The field names shared with hirdir and vakr (SI-02, SI-03, and SI-05)
  wait until the three projects agree on them. A site's `time_zone`, from
  SI-02, is built in this release.

### Fixed

- `python3 scripts/build_docs.py --help`, or `-h`, prints the usage and
  builds nothing. Before, it built the whole documentation site into a
  folder named `--help`. The script now refuses any other option, a folder
  name that starts with `-`, or more than one folder, with the usage and
  the reason.
- An on-call rotation whose handoff falls in the hour that a change to or
  from summer time skips or repeats hands over at the right moment. Before,
  the turn could go back to the person before for part of that hour.
- A link's `at` with no zone is left out. Before, the page read it in the
  browser's own zone, and the server refused it.
- In `docs/INSTALL.md`, `apt remove` and `apt purge` have their own
  heading, "Removing", and a stray table heading is gone.

### Additional Notes

- TypeScript is held at 6.0.3. 7.0.2 fails: SvelteKit 3.5.2 needs 7.1 or
  later, which is not yet released, and svelte-check 4.7.9 and
  openapi-typescript 7.13.0 still need the JavaScript compiler API that 7
  no longer has.
- vakr's own setting, `time.timezone` in `/etc/vakr/config.toml`, uses the
  host's zone when it is empty. Set it to the same zone as Sunstone's and
  hirdir's, so that the three show the same times.

### Lines of Code

| Area | Files | Code | Comments | Blank |
|---|--:|--:|--:|--:|
| Backend | 36 | 11,648 | 4,381 | 2,581 |
| Backend tests | 25 | 6,571 | 320 | 1,039 |
| Web UI tests | 37 | 5,014 | 92 | 477 |
| Browser tests and benchmarks | 22 | 2,100 | 159 | 231 |
| Web UI | 103 | 20,884 | 4,319 | 1,204 |
| Packaging and CI | 15 | 753 | 223 | 92 |
| Tools | 34 | 2,677 | 2,475 | 1,248 |
| Documentation | 9 | 1,499 | 0 | 271 |
| **Total** | **281** | **51,146** | **11,969** | **7,143** |

Counted with cloc 2.06 over the files in the repository that are Sunstone's own. No dependencies or external components are included: nothing vendored or brought in from elsewhere, such as npm or Python packages or the build images, and no generated files (lockfiles, the OpenAPI schema and the types made from it, the build pins, and the sample topologies).

### Versions

| Component | Old (0.13.0) | New (0.14.0) |
|---|---|---|
| Sunstone | 0.13.0 | **0.14.0** |
| Python | 3.15.2 | 3.15.2 |
| FastAPI | 0.165.1 | **0.167.0** |
| Starlette | 1.10.0 | 1.10.0 |
| Pydantic | 2.14.4 | 2.14.4 |
| Uvicorn | 0.55.0 | **0.56.0** |
| PyYAML | 6.0.4 | 6.0.4 |
| Node.js (builds the web UI) | 26.14.0 | **26.15.0** |
| Svelte | 5.60.2 | 5.60.2 |
| SvelteKit | 3.4.1 | **3.5.2** |
| Vite | 8.4.1 | **8.4.2** |
| TypeScript | 6.0.3 | 6.0.3 |
| MapLibre GL JS | 6.20.0 | **6.22.0** |
| Cytoscape.js | 3.35.0 | **3.35.1** |
| pytest | 9.2.0 | 9.2.0 |
| Ruff | 0.17.6 | **0.17.7** |
| ty | 1.1.0 | **1.3.0** |
| Vitest | 5.1.2 | 5.1.2 |
| Playwright | 1.65.2 | **1.66.0** |
| uv (package build) | 0.13.12 | **0.13.14** |
| nfpm (package build) | 2.49.0 | **2.49.1** |
| Ubuntu (package target) | 26.04 | 26.04 |

## 0.13.0

Every component and dependency is at its newest release, Node.js 26 among
them. TypeScript alone is held back. The documentation is in `docs/` now,
published as a site and installed with the package.

### Changed

- Node.js 26 builds the web UI: 26.14.0, from 24.22.1. Building from
  source needs Node.js 26 now.
- Every other component and dependency is at its newest release, but
  TypeScript: FastAPI 0.165.1, Uvicorn 0.55.0, Pydantic 2.14.4, PyYAML
  6.0.4, Svelte 5.60.2, SvelteKit 3.4.1, Vite 8.4.1, MapLibre GL JS 6.20.0,
  and Cytoscape.js 3.35.0; pytest 9.2.0, Ruff 0.17.6, ty 1.1.0, Vitest
  5.1.2, Playwright 1.65.2, and Prettier 3.10.2 with its Svelte plugin
  4.2.0, which lays out 26 Svelte files anew; and in the package build, uv
  0.13.12 and nfpm 2.49.0, built with Go 1.27.4.
- The package still carries PyYAML as pure Python, built from source.
  PyYAML 6.0.4 is the first with a wheel for Python 3.15, and that wheel
  has libyaml inside it, which the package's checks refuse.
- The documentation is in `docs/`, and is published as a site at
  <https://robert-patrick-texas.github.io/sunstone/>: installing, using,
  the data model, the decisions so far, development, releasing, and a
  roadmap of what is next, what is not done yet, and what is done. The
  README keeps the introduction, running Sunstone, and links to the rest.
  The package installs `docs/` beside the README and the changelog, in
  `/opt/sunstone/share/doc/docs/`.
- Installing behind nginx is written out, in "Behind nginx" in
  `docs/INSTALL.md`: at `/sunstone/`, at the root of a site, or under
  another name.
- The decisions gain proposals for working with hirdir and vakr, SI-01 to
  SI-10. None is built yet.
- Release notes take the page's full width on GitHub, and end with the
  Lines of Code and Versions tables, which `make release-tables` prints.
  `make outdated` lists the packages with newer releases.

### Fixed

- The backend's tests and the browser tests no longer fail at some hours of
  the day. The simulated network takes devices down by the hour, and their
  discovery findings with them, and five tests named findings that were not
  always there. `create_app` takes a clock now, and those tests start it at
  a quiet moment. The browser test of an alias waits for the findings it
  began with. Four more browser tests failed at some hours or by chance. The
  test of what fixing a problem brings back picks a problem whose list shows
  a lost tunnel or site. The discovery test replays the moment it chose. The
  two discovery tests wait for the page to load before they press a key. The
  test under a path drops requests still on their way when it ends.

### Additional Notes

- TypeScript is held at 6.0.3. TypeScript 7.0.2 failed: it no longer has
  the JavaScript compiler API, and SvelteKit 3.4.1, svelte-check 4.7.9,
  and openapi-typescript 7.13.0, each at its newest, need it, so the type
  check, the API types, the unit tests, and the build all stop. It will
  be tried again when they accept TypeScript 7.

### Lines of Code

| Area | Files | Code | Comments | Blank |
|---|--:|--:|--:|--:|
| Backend | 35 | 11,536 | 4,291 | 2,535 |
| Backend tests | 24 | 6,207 | 279 | 986 |
| Web UI tests | 35 | 4,648 | 71 | 436 |
| Browser tests and benchmarks | 22 | 2,053 | 149 | 227 |
| Web UI | 99 | 20,401 | 4,123 | 1,163 |
| Packaging and CI | 15 | 753 | 220 | 91 |
| Tools | 34 | 2,677 | 2,475 | 1,248 |
| Documentation | 9 | 1,393 | 0 | 249 |
| **Total** | **273** | **49,668** | **11,608** | **6,935** |

Counted with cloc 2.06 over the files in the repository that are Sunstone's own. No dependencies or external components are included: nothing vendored or brought in from elsewhere, such as npm or Python packages or the build images, and no generated files (lockfiles, the OpenAPI schema and the types made from it, the build pins, and the sample topologies).

### Versions

| Component | Old (0.12.0) | New (0.13.0) |
|---|---|---|
| Sunstone | 0.12.0 | **0.13.0** |
| Python | 3.15.2 | 3.15.2 |
| FastAPI | 0.162.0 | **0.165.1** |
| Starlette | 1.10.0 | 1.10.0 |
| Pydantic | 2.14.1 | **2.14.4** |
| Uvicorn | 0.54.0 | **0.55.0** |
| PyYAML | 6.0.3 | **6.0.4** |
| Node.js (builds the web UI) | 24.22.1 | **26.14.0** |
| Svelte | 5.57.2 | **5.60.2** |
| SvelteKit | 3.1.0 | **3.4.1** |
| Vite | 8.3.5 | **8.4.1** |
| TypeScript | 6.0.3 | 6.0.3 |
| MapLibre GL JS | 6.16.0 | **6.20.0** |
| Cytoscape.js | 3.34.4 | **3.35.0** |
| pytest | 9.1.1 | **9.2.0** |
| Ruff | 0.17.3 | **0.17.6** |
| ty | 0.0.92 | **1.1.0** |
| Vitest | 5.0.5 | **5.1.2** |
| Playwright | 1.64.1 | **1.65.2** |
| uv (package build) | 0.13.6 | **0.13.12** |
| nfpm (package build) | 2.48.0 | **2.49.0** |
| Ubuntu (package target) | 26.04 | 26.04 |

## 0.12.0

- Rules: one override for everything that matches, beside overrides on
  one object or port. A rule is on one kind of object, with tests that
  must all hold, each by any of its patterns (`*` and `?`, ignoring case):
  name, site, region (and the regions inside it), role, platform,
  priority, kind, medium, tenant, and tag; a link's role is at the edge,
  and a rule on ports adds an interface pattern (`Gi1/0/48`, `*/0/48`).
  It does what an override does but rename and alias: tag, label, hide
  from the map or from status, lock a field at a value, and on ports,
  ignore neighbors whose names match (`SEP*`, `*-acc-*`) or take every
  row as one device. A rule matches whatever matches now, new devices
  too, and never what another rule adds.
- An override on the object wins over any rule, and a newer rule over an
  older one, where an object has one of a kind at a time (a label of a
  key, a lock of a field, hiding). Details list the rules on an object:
  those applying, those overridden there, and those it is taken out of,
  with **Not here** and **Apply here again**.
- **New rule…** in the Overrides tab, with a preview while you write it:
  how many objects it matches, where something else wins, and for a rule
  on ports, the discovery findings it would set aside and raise. **Make a
  rule like this…** on an override starts one from that object, and
  discovery offers one when a cable no one documented, or a neighbor not
  in the topology, is seen on the same port of several devices with one
  role, as access switches daisy-chained on port 48 are.
- The Overrides tab lists rules applying, not applied, and expired, each
  with what it applies on and its exceptions, to renew or withdraw. The
  handover lists rules made, withdrawn, or expired in its span.
- The simulator has a few IP phones that say they are a bridge too, as
  some do, so discovery takes them for network equipment.
- API: `GET /api/overrides` lists `rules`; `POST /api/rules`,
  `POST /api/rules/preview`, and `POST /api/rules/{id}/withdraw`,
  `/renew`, `/except`, and `/include`; the handover's `rules`.

### Lines of Code

| Area | Files | Code | Comments | Blank |
|---|--:|--:|--:|--:|
| Backend | 35 | 11,518 | 4,284 | 2,529 |
| Backend tests | 24 | 6,189 | 270 | 982 |
| Web UI tests | 35 | 4,648 | 71 | 436 |
| Browser tests and benchmarks | 22 | 2,027 | 142 | 226 |
| Web UI | 99 | 20,291 | 4,123 | 1,163 |
| Packaging and CI | 14 | 715 | 212 | 82 |
| Tools | 23 | 1,566 | 1,611 | 810 |
| Documentation | 2 | 871 | 0 | 114 |
| **Total** | **254** | **47,825** | **10,713** | **6,342** |

Counted with cloc 2.06 over the files in the repository that are Sunstone's own. No dependencies or external components are included: nothing vendored or brought in from elsewhere, such as npm or Python packages or the build images, and no generated files (lockfiles, the OpenAPI schema and the types made from it, the build pins, and the sample topologies).

### Versions

| Component | Current (0.12.0) |
|---|---|
| Sunstone | 0.12.0 |
| Python | 3.15.2 |
| FastAPI | 0.162.0 |
| Starlette | 1.10.0 |
| Pydantic | 2.14.1 |
| Uvicorn | 0.54.0 |
| PyYAML | 6.0.3 |
| Node.js (builds the web UI) | 24.22.1 |
| Svelte | 5.57.2 |
| SvelteKit | 3.1.0 |
| Vite | 8.3.5 |
| TypeScript | 6.0.3 |
| MapLibre GL JS | 6.16.0 |
| Cytoscape.js | 3.34.4 |
| pytest | 9.1.1 |
| Ruff | 0.17.3 |
| ty | 0.0.92 |
| Vitest | 5.0.5 |
| Playwright | 1.64.1 |
| uv (package build) | 0.13.6 |
| nfpm (package build) | 2.48.0 |
| Ubuntu (package target) | 26.04 |

## 0.11.0

- Overrides: Sunstone's own exceptions to what the topology says, for a
  status dashboard fed by tools that do not always say things the way the
  operations center needs. Kept apart from fixes and never sent to a
  source of truth, each is on one object or port, with a note, who made
  it, when, and an optional expiry. **Override…** in any object's details
  makes one:
  - **Rename** a device, external node, or site: every view, list, and
    search shows the new name, and details give the topology's. A device's
    or external node's name in the topology stays its key underneath.
  - **Alias**: another name discovery and search match.
  - **Tag** and **Label** (key and value), shown in details and found by
    search.
  - **Hide from the map**: left out of every view, with "N hidden from the
    map" and a switch to show them in the legend.
  - **Hide from status**: counts toward no status and raises no problem,
    as priority ignored on the link, a port channel's members, the device,
    every device at a site, or the external node; what it cuts off still
    counts.
  - **Lock a field** at a value, whatever the topology says later: details
    say "Locked here", and "the topology says access" when it differs.
  - On a port: **One device on this port**, merging every CDP and LLDP row
    there into one neighbor, or **Ignore a neighbor**.
- Discovery offers overrides under a neighbor not in the topology on a
  documented port: an alias for the device documented there (a switch
  whose LLDP still sends its old hostname is settled at every port), one
  device on the port, or ignoring the neighbor there.
- The Overrides tab (`x`) lists every override, flagged, applying, not
  applied, and expired, to renew or withdraw. One whose target is gone
  after the topology file is replaced is kept, not applied, and does not
  stop the server. The handover lists overrides made, withdrawn, or
  expired in its span.
- A device rated ignored now keeps its own going down out of status,
  problems, Events, the time slider, and the handover's outages.
- The simulator has a switch renamed whose LLDP still sends its old
  hostname, and a WAN optimizer inline between a WAN edge router and the
  core that answers LLDP itself while CDP passes through: both are found
  by discovery as a device not in the topology on a documented port.
- API: `GET /api/overrides`, `POST /api/overrides`, and
  `POST /api/overrides/{id}/withdraw` and `/renew`; `--overrides` and
  `overrides.json` in the state directory; the handover's `overrides`.
- Fixed: a fix accepted no longer carries into the documentation a value
  an override set on its link.

## 0.10.0

- Priorities on cables and circuits: `ignored`, `low`, `medium`, or
  `high`, for how far an outage climbs and how urgent its problems are.
  An ignored one counts toward no status and raises no problem, as an
  access port users come and go on; a low one degrades its site at most;
  a medium one climbs as every link did before; a high one climbs too,
  and its problems come first, marked High, in Problems (a group of their
  own, by kind or by region), on the wall display, and in the handover. A
  link's own `priority` comes first, then one its devices or its far end
  give (a device's `high` puts its own problems first too), then the
  default for its roles: low for access and interconnect, which the party
  downstream answers for first, and medium for the rest. `priorities`
  changes the defaults. Nothing is high unless the topology says so.
- Link details give a link's priority, where it comes from, and what it
  does ("Low · access, by default · degrades its site at most"), and who
  answers for it first ("Alpha (tenant)", or the enterprise); a problem
  says it too ("Alpha answers first"). Port channels give each member's.
  Search finds links and devices by it ("high priority").
- Resources: what the enterprise depends on beyond its own networks, such
  as a way out to the world, a cloud, or a partner, each with a status of
  its own. `resources` lists each one's circuits (by enterprise CID),
  tunnels, fabrics, and other resources. A resource is operational while
  every member is up and reached from the core, degraded when any is down
  or cut off, and offline when none can be used. The map draws each as a
  hexagon amid its members' sites, and the logical view as a node joined
  to its members, colored by status with Live on. Its details list its
  members and how each is now, and what it is part of; a circuit, tunnel,
  or fabric names the resources it is in. Problems, the wall display, and
  the handover list those not operational; a "what if" says which it
  changes and how; search finds them by name, tag, or description.
- The handover leaves ignored links out of its outages, and Events and the
  time slider their going down and coming back.
- The layered sample rates the data center interconnect's E-Lines and the
  data centers' Internet circuits high, and has five resources: Global
  Access (the ways out at the TIC gateways), Research Peering, Nimbus
  Cloud access, Acme Logistics, and Branch VPN.
- API: `GET /api/status` gives each resource's status, reasons, and
  members; `POST /api/impact` the resources a "what if" changes; problems
  carry `priority` and `responsible`; the handover gives its resources.
- Fixed: the page failed ("500") with a network selected and Live on when
  a shared risk new at that moment had the same consequence as one on the
  network as documented.

## 0.9.0

- What each connection is for at the edge of the enterprise. Links,
  tunnels, and fabrics take `edges`: access, transit, interconnect,
  ingress, egress, peering, and open, as routing policy at each site sets
  them. Where the far end leaves no doubt they are implied: transit across
  a provider between two of our devices, access for a tenant's device,
  interconnect for a partner's, egress for an application's. A circuit
  into a transport says them or reads **TBD**. A link's details list them,
  each with what it does to the security boundary ("Egress · Crosses it
  outward; inbound only as replies"), and search finds them ("egress",
  "tbd").
- What carries each connection. A link's `medium` (fiber, copper, twinax,
  radio, microwave, cellular, satellite) and its path: our own cable, a
  provider's `cross-connect` (as between co-location cages), or a
  carrier's circuit.
- The IDs operations staff quote. Links, tunnels, and fabrics carry the
  enterprise's own CID (`enterprise_cid`; a cable ID on our own cable) and
  the carrier's (`circuit_id`, free-form, so it can hold the local
  exchange carrier's too). Each is the same at the A and Z sides unless
  the Z side has its own or none; into a shared transport, the Z side has
  none. A circuit is named by the enterprise's CID wherever Sunstone names
  it, the carrier's line on a problem gives both, and search finds either,
  or any part of the carrier's.
- Discovery across circuits. Each link says what LLDP and CDP show on our
  port (`neighbors`: the far end, the provider's equipment, or nothing),
  and discovery checks circuits into a transport and links to someone
  else's device too, not only cables. A circuit showing other than it
  says, or one that does not say, is a finding that offers to document
  what is seen ("Document that Circuit TPA-INET-01 shows the provider's
  equipment"), reviewed and accepted like any other fix.
- Our own devices across the boundary. One of our devices seen across a
  link for anything but transit means the boundary is not where it is
  documented; it comes first among the findings.
- Phones and printers on access ports no link documents are endpoints:
  counted, not findings. A switch there still is one.
- A transport joins only the circuits into it that are for transit, or
  whose roles are TBD: a circuit for peering, open, ingress, or egress
  alone carries none of our traffic between our sites, for reach, paths,
  tunnels, and status.
- The layered sample has a research network, peering at IAD and open at
  DAL; a DMZ (ingress) on the data centers' Internet circuits; local
  breakout (egress) at the branches with both transports; co-location
  cross-connects between IAD's halls; a microwave circuit; a circuit whose
  sides have their own IDs; and Tampa's Internet circuit, still TBD.
- An external node whose application we use (a cloud, a SaaS) is
  `kind: application`, not `service`: a service edge is where we publish
  our own, which Sunstone calls ingress. `terms` takes `application` in
  place of `service`.
- Carrier Ethernet. A transport can be a layer-2 service, `service: e-lan`
  (VPLS, EVPN) or `e-tree` (EVPN with root and leaf policies), with its
  `technology`; a point-to-point circuit can be an `e-line` (VPWS, a
  pseudowire, 802.1Q-in-Q) or an `e-access`. An E-Tree circuit is a
  `root` or a leaf. Across a layer-2 service our own routers see each
  other, so a circuit into one can show the far end (`neighbors:
  far-end`), and one port sees several. A leaf reaches only the roots:
  reach, paths, status, impact, and "what if" go from leaf to leaf through
  a root's router, and a leaf with no root reached is cut off from the
  E-Tree. A path between two leaves reads "via Harbor E-Tree › dal-wan-02 ›
  Harbor E-Tree".
- MACsec, as a connection of its own: a tunnel with `kind: macsec`, on the
  physical ports, carrying a network inside the boundary across the
  provider. It rides the link at its ports, or two circuits into one
  layer-2 service, and is up while they are. Its far end can be someone
  else's device. Its `neighbors` says whether LLDP and CDP run `inside` it,
  `alongside` it in clear, or `none`; what the port shows stays its link's
  to say. Only inside does seeing the far end vouch for the encryption. A
  link's details list the MACsec on its ports and how LLDP and CDP relate
  to each; a MACsec connection's details say what it is carried on.
- Port channels with a CID of their own. `lags` lists each channel by its
  two port-channel interfaces, with its `enterprise_cid` (and a `circuit`
  for a carrier's bundle); its members, one or more, are the links whose
  ends name it with `lag`, each with its own cable or circuit ID. A
  bundle's details give the channel's CID and each member's, a member's
  says which channel it is in, and search finds a channel by its CID.
- Neighbors over CDP, LLDP, or both. Discovery takes rows naming one
  device on one port as one neighbor, however differently the protocols
  describe it: a short name and one with a domain, NX-OS's name with its
  chassis serial over CDP, a management address, or an LLDP chassis ID
  alone beside the one device seen over CDP. A port can have several
  neighbors.
- What a port shows can be more than one thing: `neighbors: [provider,
  far-end]` for a circuit whose NTU answers LLDP while CDP passes through
  to the far end. A port showing only one of them is a finding offering
  to document what is seen.
- Two leaves of an E-Tree that see each other are a finding of their own:
  the carrier is not keeping its leaves apart, or the roles are
  documented wrong.
- CDP over tunnels. Point-to-point tunnels are compared where CDP is seen
  over them: a tunnel's details say whether its far end is confirmed, and
  the Discovery list has a tunnel seeing another device or another tunnel
  interface than documented. A tunnel CDP does not run over is never a
  finding. MACsec that LLDP and CDP run inside is checked on its port.
- Paths name the transports they cross ("Harbor E-Tree", not
  "transport:Harbor E-Tree"), and give each side's own interface only.
- The layered sample has carrier Ethernet (`metro`): two E-Lines between
  the data centers in one port channel, each member with MACsec for dci
  and LLDP and CDP inside it; an E-LAN joining Dallas, Fort Worth, Austin,
  and San Antonio, three of them over the local exchange carrier's
  E-Access, with MACsec for corp and LLDP and CDP alongside it in clear;
  an E-Tree rooted at the data centers with four branches as leaves; and
  Austin–San Antonio as an 802.1Q-in-Q E-Line, a port channel of one
  member, whose NTU answers LLDP while CDP passes through. The samples'
  other port channels have CIDs too.

## 0.8.0

- Problems and Events follow the networks chosen in the header. Choosing
  grey keeps the lists to what is grey's: its own devices, links, and
  tunnels, and those of the networks beneath it at grey's sites, as the
  Logical view draws them; a problem is grey's too when it takes something
  from grey. Problems says how many it leaves out ("2 not in corp"), and
  lists only grey and what it rides among the networks not working. The
  counts in the header and tab are still of every problem.
- Problems by region. **By kind** and **By region** switch how Problems
  is grouped, and `j` steps through them in the order shown. The regions
  are the chosen network's own when it names some (grey-west, grey-east),
  else the topology's. Events stay in time order, with a menu to keep them
  to one region.
- A site's details list the networks there and the site's status in each,
  the whole network first: "grey · Degraded · GREY-ATL-DAL down", or
  "red-alpha · Operational\* · blue degraded at DAL". Clicking one selects
  it.
- The Logical view draws the tunnels spokes have built to each other at
  the moment, thinner and with shorter dashes, as the map does, and says
  how many: "corp · 20 sites · 4 spoke to spoke now". They come and go
  without moving the view.
- Fixed: a network's details read "Hall Blocation" for a location not
  working; it is "Hall B location".
- Fixed: `make dev-api` and the dev instance restart on edits to the
  topology file, as `make help` says, not only on code changes.

## 0.7.0

- Problems say what they do to each network. An outage or link down names
  each named network it takes something from, and what: "corp: 2 of 63
  tunnels · BNA cut off". It is what fixing it would bring back, with
  everything else still down, so two circuits down at one branch each say
  they would bring the branch back. Its details list those networks as a
  "what if" does. `GET /api/problems` gives each problem's `networks`.
- Shared risk as things stand now. With Live on, a network's shared risks
  are worked out on top of what is down at the moment shown, and a risk
  only because of it is marked New and listed first: with IAD's Northwind
  circuit down, the Bluebonnet one beside it alone would take 7 of grey's
  15 tunnels. `GET /api/risks?at=<time>`.

## 0.6.0

- "What if" is worked out only when asked. The details panel no longer
  says on every selection what failing it would do: on the 3,000-device
  sample that took the server about a third of a second for each
  selection, and again at every live moment while something stayed
  selected. **What if it fails?** gives the whole answer, as before.
- "What if" and status are faster. On the 3,000-device sample a "what
  if" takes 90 ms instead of 0.34 s, and eight people asking at once
  wait 0.9 s instead of 2.1 s at the median: what failures are compared
  with is kept for the healthy network and for each live moment asked
  about, and status counts partitions with each link once, at the group
  that owns it. Each live moment takes 0.58 s to build instead of 0.67 s.
- Sunstone works behind a reverse proxy that serves it under a path, such
  as `https://example.net/sunstone/`, as well as at a site's root: the web
  UI asks for its files and the API relative to its own page.

## 0.5.0

- "What if" across the layers. Besides the devices a failure would cut off
  or leave without redundancy, the answer says what it does to the whole
  network and each named network it reaches: its status before and after,
  the tunnels it loses out of how many, the circuits it loses at each site
  out of how many it has there, and the sites cut off from it. A network
  that stays up says so, and why it carries a caveat: failing hou-wsw-01
  takes 2 of Houston's 4 circuits from black, and blue, grey, and red-alpha
  stay up over the other two. The details panel's line for the selection
  says the same, and the tunnels lost are drawn lost on the map and in the
  graph views. `POST /api/impact` returns `networks`.
- A carrier can fail as a whole: **What if Mesa Carrier fails?** on a
  circuit's details fails every circuit it provides (`fail=provider:Mesa
  Carrier` in a link, `{kind: provider}` to `POST /api/impact`).
- Shared risk: a network's details list what beneath it would take two or
  more of its tunnels down at once on its own, a device, a link, or a
  provider's circuits, with the sites it would cut off, worst first; items
  with the same consequence are one line, and **What if** shows one
  failing. A tunnel's details list the risks it shares, and with which
  tunnels. `GET /api/risks`.
- Fixed: a group's partitions are counted between its own parts, the
  groups directly inside it and its own devices, so a site split inside no
  longer makes its region and the whole network read partitioned; and the
  Internet joins the circuits into it when the whole is judged.

## 0.4.0

- Network status. With Live on, the whole network and each named network,
  and their regions, sites, and locations, are operational, degraded, or
  offline: a device down degrades its group; a link or tunnel down, the
  group it belongs to and the groups below holding its ends; a group no
  anchor reaches is offline and every group above it degraded; a group
  split inside is partitioned. A network is offline when no two of its
  sites reach each other, and reads operational* while what it rides is
  degraded at its sites. `GET /api/status`.
- Problems lists the networks not working as they should first; the
  Networks menu shows each one's state; a network's details say why and
  which of its groups are not operational; the wall display and the
  handover, message included, name them too.
- Tunnels in live state and history: up when their ends reach each other
  through what they ride, worked out from the circuits up, with some
  failing on their own and spokes building tunnels to each other on demand.
  Tunnels take their health's color in the graph views and on the map, and
  Events lists them going down and coming back.
- The topology can name the whole network (`name`), nest regions
  (`regions`), and divide sites into locations (`locations`, and a device's
  `location`); a named network can name its `anchors` and its own
  `regions`. The samples are called Enterprise, with nested regions, halls
  at the data centers, and anchors in the layered sample.

## 0.3.0

- WAN transports and the networks layered over them. A link can go from a
  device into a transport (the Internet, a carrier's private WAN) or to an
  external node someone else runs: a service, a partner's device, or a
  tenant's. Named networks are slices of the whole: the links that carry
  them, with the VLAN, VNI, label, or VRF each end knows them by, and their
  own point-to-point tunnels and fabrics (DMVPN, FlexVPN, AutoVPN, SD-WAN,
  GETVPN), each riding another network, so networks stack.
- A logical view without geography: the networks chosen, or every one,
  with transports, fabrics, and external nodes as nodes of their own, and
  what the networks ride drawn faintly at their sites. A tenant's network
  brings forward the places of the network it rides.
- Networks shown in every view, chosen in the header, by search, or in a
  link (`?network=grey,blue`): their tunnels as arcs on the map, colored by
  how deep they sit, and the rest faded. Sites on the map name the
  transports they have circuits into; the graph views draw transports as
  clouds and external nodes beside them.
- Details for networks, transports, external nodes, tunnels, fabrics, and
  tenants, and search for them by name, tag, technology, or kind.
- A circuit's ends are shown as its A and Z sides, as carriers name them,
  and its load each way as A→Z and Z→A; a cable's ends stay A and B.
- `terms` in the topology gives the organization's own words for these,
  such as `tenant: Customer`; search finds them by either word.
- Circuits into a transport are monitored, raise problems, and count for
  impact and paths, which cross the transport. Tunnels have no health of
  their own yet.
- The layered sample (`data/sample/layers.yaml`), built from these cases,
  and an Internet circuit at every site of the large sample, with a DMVPN
  fabric over it.

## 0.2.0

- Incidents: a problem becomes an incident, named and numbered, that other
  problems can join, with a timeline worked out from what Sunstone records
  about its devices and links (the source's events, acknowledgements, pages
  and whom they reached, maintenance, fixes) and people's notes, kept with
  it; it clears with its problems, and a postmortem summary closes it. The
  `i` key, `?incident=12`, a copyable postmortem, and the handover lists
  incidents.
- A daily update, off until enabled: `sunstone-update.timer` runs
  `sunstone self-update --unattended`, which installs only a newer release,
  leaves out one whose install failed last time, and logs to the journal.
- `hold_version` under `[update]` keeps updates that pick the release at or
  below a version.
- Behind a proxy: `https_proxy` under `[update]`; CA certificates in
  `/etc/sunstone/ca.d/` trusted for self-update, for a proxy that inspects
  TLS; `tls_strict_x509 = false` for an older inspection CA; and `api` for a
  GitHub Enterprise server.

## 0.1.0

The first release: Sunstone as a Debian package for Ubuntu 26.04 on amd64.

- Installs under `/opt/sunstone` with its own Python 3.15, with settings in
  `/etc/sunstone` and saved state in `/var/lib/sunstone/state`.
- `sudo sunstone self-update` installs a newer signed release in place, after
  backing up the configuration and state, and rolls back if the new version
  does not start; `--check`, `--version`, `--file`, and `--rollback` too.
- `sunstone check` loads the settings, topology, on-call directory, and saved
  files as the server would, and says what it found or what is wrong.
- Everything from the workshop prototype: the geographic, hierarchy, and
  topology views, live state and its history, problems and their impact,
  maintenance, on-call routing and paging, discovery against the
  documentation with fixes and expectations, and shift handovers, saved at
  each shift change and signed for by the incoming shift.
