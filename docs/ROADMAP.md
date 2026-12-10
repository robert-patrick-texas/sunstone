# Roadmap

What is next comes first, then what is not done yet, then what is done. A checked box is done. Sunstone is still a prototype for a workshop: it runs on sample data with visible results, and it connects to no other system yet (see [Decisions so far](DECISIONS.md)).

The latest release is [v0.13.0](https://github.com/robert-patrick-texas/sunstone/releases/tag/v0.13.0).

## Next

### Milestone 35 (0.14.0)

One master time zone for every time shown, as hirdir has: the `time_zone` setting, America/New_York by default. A site's own zone is information, for its local time. The field names shared with hirdir and vakr (SI-02, SI-03, SI-05) wait until the three projects agree on them (the owner, 2026-12-10). Work goes on `main`, with no milestone branch.

- [x] VERSION 0.14.0, and its CHANGELOG section opened.
- [x] The `time_zone` setting, America/New_York by default, in the settings file and as a `sunstone serve` option.
- [x] Every time shown in the master zone: graphs, the timeline, events, problems, the wall display, and the handover and incident messages, each naming the zone.
- [x] A site's own `time_zone`, and its local time on its panel.
- [x] A display zone for the view: the master zone, the selected site's, or another zone the sites use, kept in the page's address.
- [x] Times typed into forms read in the zone shown, named beside the field.
- [x] On-call rotations and shift changes: `time_zone` (the old `timezone` still read), the master zone where they name none.
- [x] Every component and dependency at its newest release, but TypeScript: Node.js 26.15.0, FastAPI 0.167.0, SvelteKit 3.5.2, Playwright 1.66.0, and the rest.
- [x] CHANGELOG 0.14.0 in the release notes format, with the tables from `make release-tables`.

### Next release

- [x] `python3 scripts/build_docs.py --help` prints its usage and builds nothing. Before, it built the site into a folder named `--help`.
- [ ] TypeScript, held at 6.0.3. 7.0.2 failed again for 0.14.0: SvelteKit 3.5.2 needs TypeScript 7.1 or later, which is only a release candidate, and svelte-check 4.7.9 and openapi-typescript 7.13.0, each at its newest, still need the JavaScript compiler API that 7 no longer has, so `npm run check` and `gen:api` stop. Try again when TypeScript 7.1 is out and those two accept it.

## Not done yet

### Installing

- [ ] The nginx files in the package, and a setup command that writes them with the site's prefix, as hirdir's `hirdir-setup --prefix` does, once the projects share one way of doing it. The steps are written out in docs/INSTALL.md so far.

### Rules and overrides

- [ ] Rules renaming by template ("BRV- as bravo-", "also `{name}.corp`"), and matching by label. Rules match on tags, platforms, roles, and names so far.
- [ ] What started or stopped matching each rule in a shift, in the handover. It lists rules made, withdrawn, and expired so far.

### Paging and on-call

- [ ] Priorities in paging: a high-priority problem paging with high urgency, and one the party downstream answers for going to them first. Urgency is by problem kind today.
- [ ] Paging for real: PagerDuty or Opsgenie for pages and schedules, so the directory and the paging service cannot disagree.

### Resources and shared risk

- [ ] Resources chosen like a network, filtering the views to their members, and shared risk for each: what one device, link, or provider would take a resource down with.

### Layer 2, tunnels, and routing

- [ ] Port channels into a transport or to someone else's device, such as two circuits bundled to a provider's PE. Channels are between two of our devices so far.
- [ ] MACsec with one connectivity association for several far ends on an E-LAN port, and to someone else's device in the samples (a cloud's direct circuit).
- [ ] Fixes for tunnels: moving a tunnel's documented end to the tunnel interface CDP shows.
- [ ] Roles checked against routing: once there is a source for BGP sessions and the prefixes exchanged, whether a circuit for peering exchanges routes only with its community, and one for egress takes none in.

### hirdir and vakr

Proposed on 2026-11-26 (DECISIONS.md, "Proposed: working with hirdir and vakr"). None is scheduled yet. SI-02, SI-03, and SI-05 wait until hirdir, vakr, and Sunstone agree on the field names (the owner, 2026-12-10).

- [ ] SI-02: shared fields under hirdir's names (`latitude`, `longitude`, `site_hid`, `hostname`, `fqdn`). A site's `time_zone` is built in milestone 35.
- [ ] SI-03: a circuit's fields as hirdir and vakr hold them (`enterprise_circuit_id`, `carrier`, `carrier_circuit_id`, `carriers`, rates).
- [ ] SI-05: one rule for port names, the same as hirdir's and vakr's.
- [ ] The old names accepted for one release, and `sunstone check` naming each one to rename.

- [ ] SI-01: hirdir's HID as the key beside the name, and saved state keyed by it; built in the same milestone as SI-09.
- [ ] SI-04: a device's model and type from hirdir's catalog, and its role from its function.
- [ ] SI-06: stacks, clusters and controller domains from hirdir's device groups.
- [ ] SI-07: operators, on-call people, teams and carriers' desks from hirdir.
- [ ] SI-08: live state from vakr as a `StateSource`, with sources set in the settings file.
- [ ] SI-09: the topology in two parts, generated from hirdir and Sunstone's own, with optional coordinates.
- [ ] SI-10: fixes to what hirdir owns written as a file for hirdir.

### Sources of truth and discovery

- [ ] Source-of-truth round trip: an import shaped like NetBox or Nautobot through an adapter, and the change set back out. Recommended for many milestones and not picked yet.
- [ ] Sources: hirdir first (SI-09), then NetBox or Nautobot import, then NMS import and LLDP/CDP discovery.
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
