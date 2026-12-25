# Roadmap

What is next comes first, then what is not done yet, then what is done. A checked box is done. Sunstone is still a prototype for a workshop: it runs on sample data with visible results, and it connects to no other system yet (see [Decisions so far](DECISIONS.md)).

The latest release is [v0.18.0](https://github.com/robert-patrick-texas/sunstone/releases/tag/v0.18.0).

## Next

Milestone 38 is not chosen yet.

### Next release

- [ ] TypeScript, held at 6.0.3. For 0.17.0, 7.1.2 failed again: svelte-check 4.8.2 checks Svelte files under TypeScript 7 only through a content mapper (`@sveltejs/ts-content-mapper`), and openapi-typescript 7.13.0 stops at `ts.factory`, which 7 no longer has, so `gen:api` fails. Try again when openapi-typescript accepts TypeScript 7.

## Not done yet

### Installing

- [ ] The nginx files in the package, and a setup command that writes them with the site's prefix, as hirdir's `hirdir-setup --prefix` does, once the projects share one way of doing it. The steps are written out in docs/INSTALL.md so far.

### Rules and overrides

- [ ] Rules renaming by template ("BRV- as bravo-", "also `{name}.corp`"), and matching by label. Rules match on tags, PIDs, models, platforms, roles, and names so far.
- [ ] What started or stopped matching each rule in a shift, in the handover. It lists rules made, withdrawn, and expired so far.

### Paging and on-call

- [ ] Priorities in paging: a high-priority problem paging with high urgency, and one the party downstream answers for going to them first. Urgency is by problem kind today.
- [ ] Paging for real: PagerDuty or Opsgenie for pages and schedules, so the directory and the paging service cannot disagree.

### Resources and shared risk

- [ ] Resources chosen like a network, filtering the views to their members, and shared risk for each: what one device, link, or carrier would take a resource down with.

### Layer 2, tunnels, and routing

- [ ] Port channels into a transport or to someone else's device, such as two circuits bundled to a provider's PE. Channels are between two of our devices so far.
- [ ] MACsec with one connectivity association for several far ends on an E-LAN port, and to someone else's device in the samples (a cloud's direct circuit).
- [ ] Fixes for tunnels: moving a tunnel's documented end to the tunnel interface CDP shows.
- [ ] Roles checked against routing: once there is a source for BGP sessions and the prefixes exchanged, whether a circuit for peering exchanges routes only with its community, and one for egress takes none in.

### hirdir and vakr

Proposed on 2026-11-26 (DECISIONS.md, "Proposed: working with hirdir and vakr"). SI-02, SI-03, and SI-05 were built in milestone 36 (v0.15.0, under Done). Since 2026-12-12 the projects share records as a bundle in one format, kept in [netops-contract](https://github.com/robert-patrick-texas/netops-contract) with the decisions that bind every project (D-01 and on).

SI-01 and SI-09 were built in milestone 37 (v0.16.0, under Done), on hirdir 0.9.27's bundle. SI-08 waits for vakr's integration reader.

- [ ] SI-01's rest: `external_ids` for a record matched to vakr's without hirdir (D-02), and discovery findings that name a device kept by its HID; an expected mark on one is lost when hirdir renames the device.
- [ ] SI-04: a device's vendor and type from hirdir's catalog, and its role from its function. Its `pid`, `model_name` and `platform` come from the bundle since milestone 37.
- [ ] SI-06: stacks, clusters and controller domains from hirdir's device groups.
- [ ] SI-07: operators, on-call people, teams and carriers' desks from hirdir.
- [ ] SI-08: live state from vakr as a `StateSource`, with sources set in the settings file, read with vakr's integration reader and never a kiosk token. Until then, a busy or congested link's problem names the link's speed; vakr's percentages, of a circuit's rate where it gives one, come with SI-08. The page matches a live reading to its link by the port's name as written, so vakr's port names need the one rule there too (SI-05).
- [ ] Circuit segments in the order of their path, with where each hands over, once hirdir builds them (its P-348). A circuit's `carriers` is a list in no order so far, and each ID stands alone.
- [ ] SI-10: fixes to what hirdir owns written as a file for hirdir.

### Sources of truth and discovery

- [ ] Source-of-truth round trip: an import shaped like NetBox or Nautobot through an adapter, and the change set back out. Recommended for many milestones and not picked yet.
- [ ] Sources: NetBox or Nautobot import, then NMS import and LLDP/CDP discovery. hirdir's bundle is read since milestone 37 (SI-09).
- [ ] The change set to the source of truth: sent to NetBox or Nautobot once there is one, each change dropped once the source has it.
- [ ] Discovery for real: a collector reading LLDP-MIB and CDP-MIB, or an NMS's neighbor tables, as a `DiscoverySource`.

### Live state and monitoring

- [ ] Live state from real sources: vakr first (SI-08), then other monitoring tools, each as a `StateSource`. vakr needs the read-only integration role its design calls for, and its round-trip times are per device, not per link. Each source needs history, from the tool or recorded by Sunstone.

### Handover, wall display, and incidents

- [ ] The handover posted to chat or email at each shift change. The message is written; sending it to a Slack or Teams channel or a mailing list is what is left.
- [ ] The wall display showing when no one has signed for the handover of the shift on now, as the header does, and which incidents are open.
- [ ] Incidents to and from a ticketing system (ServiceNow, Jira), once there is one. The postmortem is written; filing it is what is left.

### Capacity and speed

- [ ] Capacity trends: 30 days of load, and when each link crosses 80% and 95%.
- [ ] Frame rates on real GPUs: `make bench` on the hardware the NOC uses. The map and the fully expanded graphs are the ones to watch; the container's software rendering gives 6 to 12 fps zooming the map.

## Done

Newest first. Versions 0.3.0 to 0.5.0 were never released on their own: v0.6.0's release notes cover them.

### v0.18.0 (2026-12-25)

- [x] Problems before their effects, from [the decisions](DECISIONS.md) of 2026-12-24: each problem says since when and who has it (`began` and `history_since` on `GET /api/problems`), its details follow the order of the work, the tabs of the lists stay in sight, and the top bar is one row with a **More** menu. On the wall display, nothing covers the states or the clock.
- [x] The details of a link and of a site start with their state, from the same decisions: since when, load, and the last 24 hours for a link; the names of what is down for a site, its circuits, and its devices, worst first; the rest in parts that open. `GET /api/problems` gives `wrong`, since when each device and link that is not as it should be has been so.
- [x] Every component and dependency at its newest release but TypeScript.

### v0.17.0 (2026-12-22)

- [x] One look for Sunstone, hirdir, and vakr, from [the decisions](DECISIONS.md) of 2026-12-21: seven shared themes in `frontend/static/themes`, copied whole, with a test that they stay unchanged. The layout of each view stays as it is.
- [x] The theme menu in the header, its command in search, and its key, `t`. The browser keeps the choice; Dark is the default, and the wall display is Dark whatever is saved.
- [x] The page, the map, the graphs, and the charts in each theme's colors, checked for color blindness, with a light map style.
- [x] Reports printed black on white. The shift handover and an incident no longer print as an empty page: each hid the other on paper.
- [x] Small faults in the words and counts of the lists and details, and a cover by the person who is on call already refused.
- [x] Every component and dependency at its newest release but TypeScript.

### v0.16.1 (2026-12-21)

- [x] Svelte 5.63.0: each `class:` moved to the `class` attribute, or to a `data-unplaced` attribute on the two graph containers, where Cytoscape adds a class of its own; each `{@const}` to a declaration tag with `$derived`.
- [x] The browser tests run in a container with no network (`make e2e`), so network changes on the host cannot fail them.
- [x] Every component and dependency at its newest release but TypeScript.

### v0.16.0 (2026-12-20)

- [x] Milestone 37: hirdir's bundle read by `sunstone import` into a generated part beside Sunstone's own (SI-09), and hirdir's HID as the key (SI-01): link ids made of each end's key and port, saved state that follows a rename or a replacement, and the first matches confirmed in one file.
- [x] A device watched by ping alone counts as usual; the import names each circuit drawn at 1000 Mb/s for want of a speed, and each device it leaves off a circuit.
- [x] A device's and an external node's model in hirdir's fields, `pid` and `model_name`, and `platform` for the operating system family.
- [x] Every component and dependency at its newest release but TypeScript and Svelte.

### v0.15.0 (2026-12-16)

- [x] Milestone 36: the field names shared with hirdir and vakr (SI-02, SI-03, SI-05), with no old names kept: one value for each ID (`cable_id`, `enterprise_id`, `enterprise_circuit_id`), `carrier` for `provider`, a circuit's other carriers and rates, a device's host name and FQDN, and one rule for port names.
- [x] Site positions from a US address (the US Census Bureau's 2025 data), "Needs location" on the map, and Find position online (the Census geocoder or a Nominatim server, both off by default).
- [x] Discovery matches each device's name, host name, and FQDN; a finding seen earlier comes back within seconds after an override or a rule changes.
- [x] Faster loading of the topology, and every component and dependency at its newest release but TypeScript.

### v0.14.0 (2026-12-10)

- [x] Milestone 35: one master time zone for every time shown, as hirdir has: the `time_zone` setting, America/New_York by default; a site's own zone and its local time; a zone menu in the header; times typed in the zone shown; on-call `time_zone`; messages that name their zones.
- [x] Every component and dependency at its newest release but TypeScript, with Node.js 26.15.0.
- [x] `python3 scripts/build_docs.py --help` prints its usage and builds nothing.

### v0.13.0 (2026-12-04)

- [x] Milestone 34: every component and dependency at its newest release but TypeScript, with Node.js 26, and tests that no longer fail at some hours of the day.
- [x] Documentation and organization: this roadmap, the README's sections moved into `docs/`, the documentation site on GitHub Pages (`make docs`), installing behind nginx, `docs/` in the package, and the proposals for working with hirdir and vakr (SI-01 to SI-10).
- [x] Release notes at full width, with Lines of Code and Versions tables (`make release-tables`), `make outdated`, and the README "Releasing" checklist.

### v0.12.0 (2026-11-10)

- [x] Milestone 33: rules, one override for everything that matches.

### v0.11.0 (2026-11-09)

- [x] Milestone 32: overrides, Sunstone's own exceptions to what the topology says.

### v0.10.0 (2026-11-08)

- [x] Milestone 31: priorities on cables and circuits, and resources with a status of their own.

### v0.9.0 (2026-11-08)

- [x] Milestone 30: carrier Ethernet, MACsec, port channels, and CDP over tunnels.
- [x] Milestone 29: what each connection is for, the IDs it goes by, and discovery across circuits.

### v0.8.0 (2026-11-08)

- [x] Milestone 28: problems and events by network and region, a site's networks, and spoke tunnels in the Logical view.

### v0.7.0 (2026-11-08)

- [x] Milestone 27: problems across the networks, and shared risk as things stand.

### v0.6.0 (2026-11-07)

- [x] Milestone 26: "what if" on request, faster, and release notes that catch up.
- [x] Milestone 25 (0.5.0): impact across the layers.
- [x] Milestone 24 (0.4.0): network status.
- [x] Milestone 23 (0.3.0): WAN transports and overlays.

### v0.2.0 (2026-10-28)

- [x] Milestone 22: incident timeline.
- [x] Milestone 21: updates on a timer.

### v0.1.0 (2026-10-28)

- [x] Milestone 20: handover sign-off.
- [x] Milestone 19: `.deb` package and self-update.
- [x] Milestone 18: handover at shift change.
- [x] Milestone 17: shift handover report.
- [x] Milestone 16: expected findings.
- [x] Milestone 15: fixing the documentation from discovery.
- [x] Milestone 14: discovery history and replay.
- [x] Milestone 13: undocumented links on the map.
- [x] Milestone 12: discovered vs documented.
- [x] Milestone 11: alert routing and on-call.
- [x] Milestone 10: search and navigation.
- [x] Milestone 9: shareable links and wall display.
- [x] Milestone 8: maintenance and acknowledgement.
- [x] Milestone 7: scale and speed.
- [x] Milestone 6: history and replay.
- [x] Milestone 5: problems and impact.
- [x] Milestone 4: live state from a simulated source.
- [x] Milestone 3: paths between devices and saved layouts.
- [x] Milestone 2: topology view with automatic and neighborhood layouts.
- [x] Milestone 1: geographic and hierarchy views on mock topology data.
