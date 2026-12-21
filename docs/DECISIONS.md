# Decisions so far

- **Stack matches vakr's** (FastAPI, uv, ruff, ty; SvelteKit, Vite, Vitest, Playwright; TypeScript types generated from the backend's OpenAPI schema), so the two projects share tooling and patterns.
- **Data sources, eventually:** NetBox/Nautobot, LLDP/CDP discovery, existing NMS and NOC tools, and vakr for metrics. vakr covers only some devices, so its data will be an optional overlay; a device never needs vakr data to appear on the map.
- **Scale target:** 500–5,000 devices. Views start grouped (sites as points on the map, collapsed sites in the hierarchy) and open up on demand.
- **Hierarchy layout** is a small fixed-row layout rather than ELK.js. Layered-graph algorithms put every link between two different rows, which splits a redundant pair joined by a peer link onto two rows; fixed tier rows keep pairs side by side. The full 3,000-device layout takes about 40 ms.
- **Topology layouts** use fcose, whose cost climbs steeply with size. Measured on the 3,000-device sample: 0.4 s with sites collapsed, but 18 s or more for one pass over the fully expanded network (and its fast draft mode piles sites on top of each other). Above 800 nodes the layout therefore goes site by site, each site's devices alone and then the sites among each other, with a final pass that pushes overlapping sites apart. That takes about 5 s for the full sample. Expanding one site in a graph of up to 300 nodes refines the current picture instead of starting over. Layouts run in a Web Worker on plain graph data, so the page stays usable while they work; a newer layout stops one still running.
- **Site frames are backdrops, not compound nodes.** Cytoscape spends much of its drawing time on compound nodes in large graphs: walking parents and children for every style change and every edge. Frames are therefore ordinary nodes drawn behind their devices, sized by the hierarchy layout or fitted around their devices in the topology view, and following them when a device or the frame is dragged. That halved the time the page is blocked drawing the expanded sample. While panning and zooming, the graph views move a picture of the graph rather than redrawing thousands of elements each frame.
- **Live colors** were checked with a color-vision validator rather than by eye. Healthy is blue, not green: green and red are nearly indistinguishable with red-green color blindness (ΔE 4 deuteranopic), while blue, amber, and red stay apart (worst ΔE 24). Glyphs, line styles, and the legend carry the same information, so color is never the only cue.
- **Live updates** poll every 10 seconds. A full snapshot of the 3,000-device sample is 1.7 MB, under 100 KB compressed. Server-Sent Events (which vakr's API plans) would replace polling once there is a real source.
- **One copy of each moment for every viewer.** Building a snapshot of the large sample takes about 0.2 s, compressing it 0.1 s, and finding its problems 0.2 s; done per request, about 30 viewers polling every 10 seconds would fill a core. The server rounds the present down to the polling interval and builds, compresses, and analyzes each moment once, keeping the last 16. While anyone is watching it builds each new moment as it begins, and at startup it works out the day's events in the background, so viewers rarely wait for either.
- **Impact** is measured against the core: every device with the core role, where the data centers, monitoring, and the way to other sites are. A device is cut off when no path of working devices and links reaches any core device, and has no redundancy when every such path runs through one same device. Both come from one depth-first search (articulation points) from a virtual root joined to all core devices, about 5 ms on the 3,000-device sample; a "what if" runs two. Redundancy lost counts only devices that had it before, so devices that were always single-homed do not crowd the list.
- **Outages are grouped, not guessed at.** Monitoring cannot tell a dead router from a live one behind a dead circuit, so an outage names the devices and links where reach stops (both, in that case) and counts what is cut off behind them, instead of claiming a root cause.
- **History comes from the source.** The simulator can work out any moment, so Sunstone stores nothing. A real source would have to keep history itself (vakr keeps time series), or Sunstone would have to record what it sees. Events are the source's too, at 5-minute steps; the backend keeps each step's faults and loads once worked out, so the day's events take about 2 s the first time on the 3,000-device sample (about 3,900 events) and 20 ms after.
- **History charts** follow the dataviz rules used for the live colors: two lines at most per chart (round trip from each position, or load each way), in violet and aqua, validated against each other and against the status colors with color blindness, each named in the key with its latest value. Down, packet-loss, and no-data stretches sit in a strip under the plot rather than on the lines. Hovering, or the arrow keys, read out every line at one time on a line above the chart, so the readout never covers the data or runs off the panel.
- **Planned means accounted for.** A window accounts for a device when it names the device or its site, for a link when it names the link or a device at either end, and for an outage when it accounts for every link where reach stops. A problem only partly covered is not marked planned: something else may be wrong too.
- **Routes, as alerting tools have them.** Ownership is a list of rules tried in order, first match wins, with a catch-all last, the way Alertmanager routes and PagerDuty event rules work, so a NOC can read it and the order settles overlaps (a WAN circuit at a data center is the WAN team's because that route comes first). Who owns each site, device, and link is worked out at startup, and again when the documentation changes: about 40 ms for the 3,000-device sample.
- **Paging is on paper.** Sunstone records who paged which team when, and works out escalation from that, the team's policy, the rotation, covers, and the problem's acknowledgement each time it is asked, rather than storing who was told: so it is always consistent with the directory and shows correctly when replaying. Each step goes to whoever holds its role when it comes due, so a page that escalates after a handover goes to the new secondary. Connecting PagerDuty or Opsgenie would replace the record with a real page and the worked-out steps with theirs.
- **Rotations hand over at local time.** A team's turns change at the same wall-clock time in its own time zone, or the master zone, so the handover stays at 09:00 across the change to and from summer time, and that week's turn is an hour shorter or longer.
- **Discovery finds only what it can see.** A link that is down is not seen whatever the cabling, and a device that does not answer cannot vouch for its links, so neither is a finding: the first is down in Live, the second not checked. A device that answers but sees nothing at all is one finding, not one per link. Each documented link gets at most one finding, so a swapped pair of cables reads as two links on other ports, not four contradictions.
- **One network, two views of it.** The simulator's live state and its discovery are both made from one record of how the network is really cabled, so they agree the way a real network's would: the link Live shows down is the one discovery sees on another switch, and the redundancy the documentation counts on is not there.
- **Seen cables are drawn on top, not laid out.** Cables discovery sees but the documentation does not have are added to the graph after the layout is worked out (a neighbor not in the topology beside the device it hangs off), so turning discovery on and off never moves anything.
- **One comparison per run for every viewer, kept for a day.** The server keeps every run's comparison back a day (`discovery_log.py`), works each out once, fills in the day in the background at startup, newest first so recent moments are ready soonest, and compares each new run as it comes; replaying any moment is then answered from memory. Like live history, it comes from the source: the simulator can work out any run again, so nothing is stored; a real collector would keep its own history, or the log would go on disk. A run takes about 0.45 s on the 3,000-device sample, so a whole day about 45 s of background work at startup (0.2 s on the small one); it took 0.35 s before NX-OS devices reported each neighbor over both protocols, which doubled the rows their neighbors give. Getting there meant not building a full live snapshot per run: discovery asks the simulator only who is up and which ports are down, which it knows without working out any load. Caching link ids and the simulator's fixed per-link numbers also made every live snapshot about a quarter faster (275 to 200 ms on the 3,000-device sample).
- **The documentation changes; the cables do not.** The simulated network's real cabling is worked out once, from the topology file, and each version of the documentation is matched against it (`Cabling.documenting`): a cable carries the documented link at either of its ends. So a link fixed to where its cable is reads up, a retired one still carries traffic, undocumented now, and discovery stops reporting what a fix settled. A real network needs nothing like this.
- **Everything follows the documentation as it is now, history included.** Accepting or reverting a fix works everything built from the topology out again (the impact index, ownership, the simulator, the discovery log): about 0.4 s on the 3,000-device sample, then about 1 s for the present moment and 0.4 s for the discovery run when first asked for, and the day's history in the background. Replaying an earlier moment reads it against today's documentation, the way a real source's readings, kept by device and interface, would be read: a fixed link reads up all day, and its finding is gone from the day's runs too. Keeping every version of the documentation would show what Sunstone showed at the time, at the cost of a topology per change.
- **Accepted in one step, after a review against the network now.** Whoever reviews a fix accepts it, as with an acknowledgement, rather than one person proposing and another approving: with no sign-in there is no telling them apart. The review is worked out on the server by building the network as it would be documented and comparing its redundancy, and its problems now, with today's: about 1 s on the 3,000-device sample. Problems are compared by title, since a moved link gets a new id.
- **A fix only where the documentation can settle the finding.** A neighbor not in the topology needs a device documented (site, role, and all), or more likely unplugged, and a device that sees nothing needs LLDP or CDP turned on; neither is a change to a link. Two cables swapped get no fix either, since moving either link would put two links on one port. Ports are documented spelled out (`TenGigabitEthernet1/0/48`), as the device names its own port where it answers discovery.
- **Expected findings are set aside as they are served, not when runs are compared.** Each run is still compared once and kept as discovery saw it, and marking a finding expected, or withdrawing it, changes no link, so nothing is worked out again: the next request sees it. Replaying an earlier moment applies the expectations there are now, as it reads history against today's documentation. An expectation is kept by the finding's id, which stays the same while the finding lasts, so a lab switch expected on its port is expected each time it is plugged in again.
- **Expected only for what discovery cannot settle.** A link not seen may be hidden from LLDP, a neighbor not in the topology may be on a lab port, and a switch may have LLDP off on purpose: discovery cannot tell. A link on another port or device, or a cable no one documented, is the documentation being wrong, so it is fixed instead. A switch that does not answer reports no table at all, so its links each become a finding of their own; one expected to see nothing covers them, or they would come back, offering to be retired, whenever it stops answering.
- **The change set sits beside the topology file, not in it.** The file stands for the source of truth, which Sunstone reads but does not write; the change set is what would be sent to it, applied on top at every start.
- **Handover outages come from events, grouped as the events list groups them.** Each device and link is down from one event to the next; devices at one site that went down at the same step are one outage, with the links at that site that went down then, so a branch losing its circuits reads as one line. As with problems, nothing is said about why. A device or link that came back with no event saying it went down was down before history begins. On the 3,000-device sample a 12-hour handover has about 190 outages: about 13 at whole sites, 36 circuits, and 140 single devices, so single devices come last and are folded after the first 10.
- **The handover is worked out on the server, for everyone alike,** from what it already keeps: about 0.1 s on the 3,000-device sample once the day's events are worked out at startup (about 3 s before then). It applies the same rule as live state, that acknowledgements and pages end when their problem clears, so a handover never shows one standing for a problem that is gone.
- **Acknowledgements and pages keep their problem's title.** Once a problem clears, its id ("down:dal-acc-05:tengigabitethernet1/0/1--dal-dist-01:tengigabitethernet1/0/7") is all that is left to say what it was, and working the title out again from the moment fails when the documentation has changed since. So each keeps the title it had when it was made.
- **Packaged as vakr is.** One `.deb` for Ubuntu 26.04 on amd64, built with nfpm in a clean container from the lockfiles, with everything installed under `/opt/sunstone`: its own Python 3.15 from python-build-standalone, a locked virtual environment, and the built web UI. Settings live in `/etc/sunstone` and saved state in `/var/lib/sunstone/state`. `/var/lib/sunstone` itself is root's, so the service account, which writes `state/`, cannot plant a package or backup in `update/` for root to install or restore, nor replace that directory. The package is 28 MB and takes 85 MB installed; it builds in about 70 s, and two builds of one commit are byte-identical (checked; SvelteKit's build stamp is the commit time, as vakr's). Nothing in it needs glibc newer than 2.17, and the build fails if that changes without the package saying so.
- **Self-update is Sunstone's own, modelled on vakr's.** It keeps vakr's order (verify before changing anything, back up, install with `apt-get` so dpkg's records stay right, check, roll back) without its daily timer, proxy settings, or trusted-CA commands. A release counts as working when the new version passes `sunstone check` and, if the service was running, answers as the new version within 90 s. A broken release that fails to start uses up systemd's start limit (five starts in ten minutes), which would also refuse the rollback's restart, so the update clears it before restarting; the package tests found this.
- **The daily update is opt-in, and never retries a failed release by itself.** The timer ships disabled, as vakr's does, since updating a NOC tool unattended is the operator's call. Left on, a broken release would otherwise be installed, fail its check, and be rolled back every day, restarting the service each time; so the timer leaves out the release the last update failed to install, judging by the record of the last update alone, until a newer one comes. Unlike vakr, it has no marker for releases that need an operator: nothing in Sunstone's updates needs one yet.
- **An inspecting proxy's CA is trusted by Sunstone, not the whole host.** CA certificates in `/etc/sunstone/ca.d/` are added to the system's bundle for self-update alone, as vakr does with its own directory; changing what every program on the host trusts is left to the host's administrators. Trust there only lets self-update reach GitHub: what it installs must still carry a signature from a key in the installed package, so a CA trusted by mistake cannot slip in a release. The strict X.509 profile stays on unless relaxed, since relaxing it accepts certificates Python otherwise refuses.
- **Releases are signed with Sunstone's own key**, in its own namespace, `sunstone-release`, so a vakr release signature can never pass for a Sunstone one, and the release tool is vakr's, copied with its own configuration. It refuses to release until CI has passed for the commit, so Sunstone now has a CI workflow running `make test`.
- **One version, in `VERSION`.** The Python package reads it (hatchling, as vakr), and the package, tag, and `sunstone --version` follow; `0.2.0-rc.1` becomes `0.2.0~rc.1` in the package so that it sorts before `0.2.0`.
- **PyYAML is built from source in the package build.** Its wheel for Python 3.15, published since 6.0.4, embeds libyaml in an unstripped C extension, which lintian rejects, so the build compiles its hash-checked source with hash-pinned build tools and without that optional extension: pure Python. Everything else is a hash-checked wheel. Shipping the wheel instead would need lintian overrides or a stripped copy of someone else's binary; the source build stays (the owner, 2026-12-03).
- **The package depends on `tzdata`.** The bundled interpreter reads time zones from `/usr/share/zoneinfo`, which minimal Ubuntu systems lack. Sunstone checks the master zone at every start, and any zone a site or an on-call schedule names, so without `tzdata` the service does not start. The package tests found this when only on-call rotations needed it.
- **Nothing starts on installation, and the sample shows until replaced.** The package puts the small sample in `/etc/sunstone` only when there is no topology there, and its on-call directory only with it, since it names the sample's sites. Files in `/etc/sunstone` are never dpkg conffiles, so upgrades never stop to ask about them.
- **The handover lies over everything, which stays as it is.** Closing it returns to the same view, selection, and map, and clicking an item in it steers the views underneath. Printing leaves out all but the handover.
- **Shifts are the NOC's own, not the rotations'.** Rotations say who is paged, and hand over daily or weekly; the room works in shifts, usually two of 12 hours or three of 8, so the directory says when they change. Like rotations they change at local time, so the 07:00 handover stays at 07:00 across summer time and that night's shift is an hour longer or shorter.
- **An incident is what someone says it is.** Nothing opens one by itself, and problems join only when someone adds them, since only the people on shift know that a circuit down and a site cut off are one thing. It is numbered, so it can be named on a call.
- **An incident keeps its own timeline.** The source keeps a day of history, and cleared acknowledgements and pages are kept a day more, but a postmortem may be written a week later. So the entries worked out from them are kept with the incident when it clears, and merged in whenever it is looked at; notes and its own steps are its own already. Worked out on the server for every viewer, an incident's report takes about 0.05 s on the 3,000-device sample.
- **Closing does not wait for the problems to clear.** Usually the postmortem comes after, and the report and the handover ask for it then; but a problem can last because it is understood and accepted, and its incident still needs closing. A closed incident stops following its problems, and one that comes back starts a new incident.
- **The incoming shift signs once, by name, for its own handover only.** There is no sign-in, so they give their name, as everywhere else. A signature cannot be withdrawn or changed, so the history says who took over; a handover from an earlier shift that no one signed for stays unsigned, rather than being signed late by someone who did not take over with it. The signature is kept with the saved handover, which otherwise stays as it was; signing rewrites the saved handovers file, about 0.17 s with 60 saved on the 3,000-device sample (4.4 MB).
- **A handover is saved at its shift change, worked out from history as of that moment.** A background thread saves each one as its shift changes. One missed while Sunstone was not running is saved when it starts again, or when someone next lists them, as long as history still covers that whole shift, and comes out the same: the problems, pages, acknowledgements, and who was on call as they stood at the change, so a page cleared since shows as open. Once saved it stays as it was, whatever the documentation or maintenance does later. On the 3,000-device sample saving one takes about 3.4 s before the day's events are worked out, and a saved one is served in about 0.01 s.
- **Notes are written during the shift, not at its end.** A note goes with the first shift change after it is written, so whoever notices something at 03:00 writes it down then; it can be withdrawn until it is handed over, and is kept as it was after.
- **The message is written on the server,** in the master zone, which it names, so posting it at each shift change later needs only the sending. It lists the first 10 of each section, whole sites and links before single devices, and on the 3,000-device sample comes to about 2,200 characters over 37 lines. The page adds the link back, since only it knows the address people use.
- **Acknowledgements last until the problem clears**, as in most NOC tools, then are kept a day so replaying shows them. Problem ids stay the same while a problem lasts, which is what an acknowledgement attaches to.
- **The simulator acts out maintenance.** Devices and links in an open window are down for all of it, as the work would take them down, so planned work shows up in every view, problem, and event the way it would on a real network. A real source needs nothing like this.
- **Problems and impacts are worked out on the server** (`impact.py`, `problems.py`), once per moment for every viewer, and the analysis lives in one place. The web UI keeps its own copy of the device and link health rules (`live.ts`) to color the views; the backend's copy (`LiveView`) follows the same rules, and each side's tests pin them.
- **The link is the state.** Rather than a separate "share" feature, the page keeps its address in step with what is on screen, so the address bar, bookmarks, and Copy link all work the same way, and a wall display is just a link opened on a screen. Only what differs from how Sunstone opens goes in, so links stay short and readable. A shared link to a problem names the problem; if it has cleared by the time someone opens the link, they see the network without it.
- **Search runs in the browser.** The page already holds the whole topology, so search needs no server round trip: building its index for the 3,000-device sample (about 9,000 entries) takes about 80 ms in the Playwright container, done while the browser is idle after loading, and each keystroke 1–10 ms (a single letter, which matches nearly everything, about 40 ms). Words in descriptions and notes must start a word, so "hou" does not match "without"; names match anywhere, so "core" finds `dalcore01`.
- **Keys, search, and the help share one list of commands** (`commands.ts`), so a shortcut cannot exist without being listed, and every command can be found by typing what it does. Plain letter keys never fire with `Ctrl`, `Alt`, or `⌘` held, so the browser's own shortcuts keep working.
- **Back follows places, not every change.** Every selection, view, and problem shown is a step, as clicking through pages would be; moving the map, the time slider, and Live update the current step instead, or Back would take hundreds of presses to get anywhere. The wall display never adds steps.
- **The wall shows only what needs someone.** Problems acknowledged or accounted for by planned work are counted in the bar but not shown one by one, so the wall keeps cycling through what is still open. It shows at most 10 problems in turn, most urgent first.
- **Map tiles** come from OpenFreeMap's hosted dark style; viewers' browsers need internet access.
- **A link can end beyond the network.** A circuit into the Internet or a carrier's private WAN is the circuit a NOC watches most, so it is a link like any other: monitored, a problem when down, counted for impact and paths, planned for, owned by carrier. Its B end is a transport or an external node; its A end is always one of the network's own devices, which keeps every part of Sunstone that reads links to one end to handle. The simulated cabling takes only the links between two devices (`cabled()` in `model.py`); discovery compares every link, each by what it says it shows (below).
- **A transport joins, an external node does not.** Reach, paths, and the simulator's monitoring pass through a transport as through a device, so a branch on Internet circuits alone reaches the core; but a transport is never named as the one device something depends on, and an outage stops at a circuit into one. A partner's or tenant's node leads nowhere: nothing transits someone else's network. Working out reach with the transport costs nothing measurable: about 7 ms on the 3,000-device sample with its Internet circuits.
- **What a connection is for is documented, not discovered.** A neighbor row says who is across a port: a name, a port, a model, what it says it is. It cannot say what the connection is for: an Internet circuit and an MPLS circuit both show the provider's equipment, or nothing, and the same router answers over a transit tunnel and over a backdoor cable. What a connection is for is what routing policy at its site lets across it, and with whom, so it is documented, per connection and per site, several roles at once where the policy gives them (one Internet circuit can be transit for the tunnels over it, egress for local breakout, and ingress for a DMZ): the same research network is peering at one site and open at another. The roles are the user's: access, transit, interconnect, ingress (where the enterprise publishes its services), egress (where it uses others', or breaks out to the Internet), peering (routes exchanged with a known community), and open (with the world). Sunstone implies one only where the far end leaves no doubt, and says so; a circuit into a transport reads TBD until documented, rather than a guess. Discovery checks what it can against them: one of our own devices across anything but transit.
- **A transport joins only circuits for transit.** A circuit for peering, open, ingress, or egress alone carries none of our traffic between our sites, by the policy that makes it so, so reach, paths, the tunnels riding a transport's network, and status go across a transport by its transit circuits only, and TBD ones, as before roles were documented. Without this, the research network read as a second way out of IAD for every tunnel there, through DAL. Shared risk on the layered sample is the same as before it had the research network. The whole network's status follows the rule too, as the named networks' always did.
- **Each link says what LLDP and CDP show across it.** Whether a circuit passes our devices' LLDP and CDP, shows the provider's NTU, or shows nothing depends on the provider and the service, not on what the circuit is for, so each says, as `neighbors`. Between two of our devices it is the far end unless said otherwise, as cables have always been compared, so a carrier's circuit up yet showing nothing is a finding that offers to document it. A circuit into a transport that does not say is not checked, but whatever is seen on its port is still a finding, offering to document what was seen: a real collector's report of a provider's NTU is never left unmentioned, and documenting it takes one fix. A neighbor not in the topology on a circuit's port is the provider's equipment, and on a link to someone else's device, theirs.
- **An E-Tree's leaves reach the roots, and each other only through one** (the user's rule: leaves depend on the root, and with no root reached a leaf is cut off). Each leaf's circuit leads to a corner of the transport of its own, which every root's circuit reaches too, so reach, impact, status, the simulator, "what if", and paths all follow the rule without one of their own (`transport_hops`, mirrored in the browser's paths): a path between two leaves passes the root's router, and a root router alone is named as the one device the leaves depend on. A single node for the transport, as a routed transport has, would join leaves directly, which the service forbids, and would make a leaf with an Internet circuit a way out for the others.
- **MACsec is a connection of its own, written as a tunnel** (the user's choice over a list of its own or a property of the link). It is configured on the physical port, so its ends are ports a link uses and it has no source; it carries a network inside the boundary across the provider, as a tunnel's traffic is, and shares tunnels' status, events, drawing, details, and shared risk. Unlike a tunnel, it is not routed around a failure: it rides the link at its ports, or two circuits into one layer-2 service, and is down when any of them is, so a carrier failing takes it as it takes the circuits (Mesa takes both of dci's MACsec connections, on its two E-Lines). One MACsec connection is one far end; a port on an E-LAN has one to each device it talks to. LLDP and CDP may run inside a MACsec connection, alongside it in clear, or not reach its far end at all (the user's point), and a neighbor table cannot tell which: so what the port shows stays its link's to say, and the MACsec connection says only how LLDP and CDP relate to it. Where they run inside, its far end seen proves the encryption works; alongside, only the circuit, so discovery does not vouch for it.
- **One device, however the protocols describe it** (the user's rule). CDP and LLDP describe a neighbor differently: a short name and one with a domain, NX-OS's name with its chassis serial over CDP, an LLDP chassis ID with no system name. Rows on one port that name one device, or give its management address, are one neighbor; a row that names no one beside the one device seen over the other protocol is that device too. The exception is a port documented to show two kinds of neighbor, such as an NTU answering LLDP while CDP passes through to the far end: there a row that names no one is not taken for the far end. Without this, every NX-OS neighbor would be a second, unknown neighbor on its port.
- **What a port shows can be more than one thing** (the user's choice). A carrier's NTU often answers LLDP itself while CDP passes through the service to our far end, so `neighbors` takes a list, and a port is confirmed when it shows each thing it says and nothing else; one showing only some of them offers to document what it shows.
- **The service type is the carrier's, on transports and circuits** (the user's choice). E-LAN and E-Tree are multipoint, so they are transports, drawn as clouds; E-Line and E-Access are point to point, so they are a circuit's. Only E-LAN and E-Tree change reach and discovery; the rest, and `technology` (VPLS, MPLS EVPN, VXLAN EVPN, VPWS, 802.1Q-in-Q), are said and searched. An 802.1Q-in-Q trunk is a circuit that `carries` several networks, as any trunk does.
- **A port channel has a CID of its own, and its members name it** (the user's choice). Members already said which channel they are in (`lag`), as NetBox's interfaces do, so `lags` adds only what the channel itself goes by (its `enterprise_id`), the way a tunnel has an ID of its own and rides links that have theirs; a channel of one member is still a channel. A fix that retires a channel's last member, or moves it off, retires the channel with it, rather than leaving documentation the loader would refuse.
- **CDP over a tunnel is compared where it is seen, and never missed** (agreed in milestone 23). CDP runs over some point-to-point GRE tunnels and not others, and over multipoint ones not at all, so a tunnel with no CDP neighbor is checked "without CDP", never a finding; one whose far end is another device, or another tunnel interface, is a finding with no fix (the user's choice), since fixes change links only. MACsec is checked on its port where LLDP and CDP run inside it: not seeing its far end there while up is its circuit's finding.
- **Endpoints are access, not findings.** A real collector sees every phone and printer on every access port, none of them documented, and would otherwise bury everything else. A neighbor that says it is only a phone or a host, on a port no link documents, is an endpoint, counted for its switch; one that says it is a switch, a router, or an access point stays a neighbor not in the topology, as the lab switches are.
- **The enterprise's ID in three fields, one value each** (the owner, 2026-12-16, for SI-03). A circuit's ID is its `enterprise_circuit_id`, our own cable's is the link's `cable_id`, and a port channel's, tunnel's, or fabric's own is its `enterprise_id`. The carrier's ID is the circuit's `carrier_circuit_id`, free-form, since the local exchange carrier's ID often travels with the carrier's. Each is one value for the whole connection, as in hirdir and vakr. Until 0.15.0 one field, `enterprise_cid`, held a circuit's ID and a cable's, and each ID could differ by side, the Z side being the A side unless it said otherwise. An ID that belongs to one side alone is now a carrier's, in the circuit's `carriers` with its `side`. A connection is named by its circuit's `enterprise_circuit_id` wherever Sunstone names it, else by its `cable_id`, else by the carrier's ID; the carrier's is given where staff call the carrier. These IDs stand alone: the segments of a circuit, in the order of its path, wait for hirdir to build them (its P-348).
- **Networks are slices, not kinds of link.** A link says which networks it carries, with the numbers each end knows them by, since VLAN 30 at one end can be VLAN 400 at the other, and Tunnel12 can meet Tunnel36. Tunnels and fabrics are lists of their own, not links: impact and problems stay physical, since a tunnel counted as a link would be a second path beside the very circuit it rides, overstating redundancy. A "what if" follows failures through the layers separately (below).
- **NetBox's and Nautobot's names where they have the object**: tenants, provider networks (transports here), and tunnels with hub, spoke, and peer terminations, so importing from them later is a mapping, not a translation. An organization's own words for these (`terms`) go in the topology file and change only what is shown and what search finds; the file itself keeps Sunstone's keys, so there is one format.
- **A transport has no place on a map.** The map keeps to geography: sites name the transports they have circuits into, and tunnels are arcs between sites. The logical view gives transports and fabrics places of their own, abstract rather than geographic, with what the networks shown ride drawn faintly only at their own sites: the whole of the circuits under grey is every circuit there is. A layout puts a transport in the middle of the sites whose circuits go into it, often on the hubs or on a fabric over it, so afterwards transports, fabrics, and external nodes are moved off anything they landed on.
- **Colors say how deep a network sits, not its name.** Networks named red or blue are names; drawing them in those colors would make the red network read as down. Color shows depth instead: aqua over the circuits, violet over another, orange three or more deep, the reference palette's three hues that pass every color-vision check on this background with all pairs shown at once, run through the data-visualization validator. Violet is close to the live blue and orange to the live red, so tunnels are always dashed and named, and turn gray while live state is shown. The logical view of the 3,000-device sample (63 sites, the Internet, and a DMVPN fabric) lays out in 0.4–0.9 s in the worker and draws in about 12 ms.
- **Status by the rules agreed for it, worked out on the server.** Every group's state comes from what is down in the snapshot, as problems do, once per moment for every viewer: about 0.09 s on the 3,000-device sample (0.15 s before 0.6.0), in a moment that takes 0.58 s to build. Whether a group is partitioned is counted with each link once, at the group that owns it: only those can join its parts, since a link further down lies inside one of them. Counting every group's devices with every link inside it, as before, gave the same counts (checked on 4,200 random sets of failures in the three samples) and took most of the time. How deeply groups are defined decides what climbs: a site without locations keeps a floor cut off to itself, but a location cut off raises every level, as a site does. Links into a transport belong to the whole, so one of a site's four Internet circuits down degrades the site, its region, and the whole; that is why a large network's circuits read degraded nearly always, and why its regions and sites carry the useful part.
- **Every cable and circuit is the enterprise's; its priority says how far its outage climbs** (the user's model, over leaving connections that are not for transit out of the enterprise's status). The ratings are ignored, low, medium, and high: low stops at the site, ignored counts nowhere, medium climbs as every link did before, and high climbs too and comes first in Problems. The defaults follow who answers for a connection first: access and interconnect are the party downstream's (the tenant, partner, or application at the far end), so low; transit, ingress, egress, peering, and open are the enterprise's, so medium. Internal cables and TBD circuits are the enterprise's too, so medium (Sunstone's choice). Nothing starts high: the admins say what supports mission essential functions. In the layered sample, Alpha's encryptor's cable at DAL (DAL-C0022) down used to degrade the whole network, Central, South, grey, grey-west, and red-alpha; now it degrades DAL and Hall B in each, and red-alpha says that grey is degraded beneath it at DAL. The research network's open circuit at DAL is the enterprise's to answer for, so it still degrades the whole network and black, and Global Access with them. Status takes no longer for it: 50 ms on the 3,000-device sample with ten random links down, against 58 ms before (within run-to-run noise).
- **A priority limits only how far a link's own outage climbs.** Reach, offline, and partitions ignore it, so a site whose only way in is an ignored cable is still offline when the cable is down; and a resource counts its members whatever their priorities, so an ignored circuit in one still degrades it. An ignored cable or circuit raises no problem of its own, though an outage it causes is still one. Its outage is not hidden from the views: Live still draws it down.
- **Priorities are worked out in the browser too,** by the same rules as the server's (`priorities.ts` mirrors `ratings` in `model.py`, as `connections.ts` mirrors the roles), so link details can say where each comes from ("Low · access, by default", "High · set on the link"); problems carry theirs from the server.
- **A resource is judged by whether the enterprise can use its members** (the user's rule: operational when all are up and reached, degraded when any is down or cut off, offline when none can be used). Reached is from the core, as impact measures it, so a circuit up at a site cut off from the core is cut off. A fabric counts by the tunnels it always has, not those built spoke to spoke on demand, and a group fabric (GETVPN) by its members; a resource inside another is one member with its own status. Resources are worked out with the networks' status, once per moment for every viewer: 0.7 ms for the layered sample's five.
- **Offline is about the network, not where it is watched from.** A group no anchor reaches is offline, but the whole network is offline only when no two of its sites reach each other: sites cut off from the hubs still work together. Partitioned compares how a group's parts reach each other inside it with how they do when everything works, so sites joined only across the Internet are not partitioned for being built that way.
- **A tenant's network reaches across what it rides.** It has no tunnels of its own, so its handoffs reach each other when the network it rides joins them now: red-bravo loses Memphis when grey does.
- **Tunnels are worked out from the circuits up,** each riding a network whose own tunnels are already settled, so blue's state decides grey's. A tunnel to an external node is up while its device reaches a transport through what it rides. The physical status and impact still count only cables and circuits.
- **"What if" follows failures through the layers on the server.** The tunnels riding what fails are worked out again from the circuits up, as the simulator works them out: a tunnel live state shows down stays down, and spoke-to-spoke tunnels built now stay up while their ends reach each other. Every network's status is then worked out by the rules live status follows, both with and without the failures, so the two are compared alike. A network is listed when it loses a tunnel, a link, or a site, or its status, reasons, or caveats change; that is how "blue stays up" comes to be said, from the caveat black's lost circuits give it. What the failures are compared with, every status without them, is the same for every failure asked about at one moment, so it is worked out once for the healthy network and once for each live moment asked about, and kept for the last 16 moments. Through the API on the 3,000-device sample, a "what if" takes 90 ms on the healthy network and 106 ms at a live moment (0.34 s and 0.38 s before 0.6.0); eight people asking at once wait 0.9 s and 1.4 s at the median (2.1 s and 3.0 s before), since one server process works them out in turn. It is worked out only when someone asks: selecting something asks nothing.
- **Shared risk is what takes two or more tunnels down at once, on its own.** Every device and link in the networks beneath a network, other than its tunnels' own ends, and every carrier on the circuits among them, the primary one and the others, is failed alone on the network as documented with everything up; those that take two or more of its tunnels are its shared risks, ranked by the sites they cut off, then the tunnels they take, so what a network cannot ride out comes first. A branch's one Internet circuit taking both its tunnels to the hubs is a risk, but its MPLS tunnels keep the branch in corp. A carrier counts because the circuits it is on fail together when it does, at different sites and into different transports; a transport does not, since the Internet as a whole does not fail. Worked out once per version of the documentation, in the background at startup: about 0.07 s on the layered sample (62 risks over 5 networks) and 0.1 s on the 3,000-device one (68 over corp). With Live on, they are worked out again on top of what is down, once for each set of things down and kept for the last 16 (0.08 s on the layered sample, 0.12 s on the 3,000-device one): only what is still up is failed, only tunnels still up count, and an item is new when it was no risk of that network on the network as documented. New items are a risk of their own, apart from old ones with the same consequence, so the one circuit left at a site does not hide among the carrier and switches that were risks already.
- **A problem says what fixing it would bring back** (the user's choice over saying what it does on its own). Everything down now is compared with everything down but it, so when two circuits down at a branch only together take it off blue, each says fixing it brings the branch back, which is true of each and says what to fix; on its own, each would say that blue stays up, exactly when it does not. Fixing an outage brings back its devices down and every link down at it or inside it; a tunnel down while everything it rides works is down of its own accord and stays down. Only named networks are answered: the whole network's part is the problem's physical impact, and its status is most of the work (74 ms on the 3,000-device sample, against about 1 ms for each named network). Answers are worked out while each moment is built and kept for as long as the same things are down, since problems last minutes and moments come every 10 seconds: on the 3,000-device sample, about 55 ms for its 10 or so outages and links down when what is down changes, and 3 ms otherwise.
- **A partition is counted between a group's own parts:** the groups directly inside it, each taken as one, and the devices in it directly. Counting every device as a part made a site split inside itself read as its region and the whole network partitioned too, which rule 1 already keeps at the site; a "what if" of hou-blu-01 had the whole network "partitioned into 20 parts". The Internet joins the circuits into it, which belong to the whole, so sites joined only across it are not partitioned at the top.
- **Problems and events follow the networks chosen, by the logical view's rule.** Something is theirs if it is part of one of them, or of a network beneath one at that network's sites: with grey chosen, a circuit down at a grey site is grey's, though only black carries it, and one at a site grey does not reach is not. A problem is also theirs when it takes something from one of them, or when what it fails or cuts off is theirs. The header and tab keep counting every problem, so choosing a network never hides that something is wrong elsewhere, and the list says how many it leaves out.
- **Regions are the chosen network's own, else the topology's.** With one network chosen that names regions (grey-west, grey-east), problems and events go by those; otherwise by the region each site is in, and sites in none are in "No region". A problem goes under the region of its one site (its device's, its site, or its first link's A end); an event row is kept for a region when anything it is of is there, so a circuit between two regions shows under both. Events stay in time order, with the region a filter rather than a grouping, since what happened when is the point of them (the user's choice).
- **Spoke-to-spoke tunnels are drawn as live state reports them,** not listed in the topology: DMVPN-INET's 15 spokes in the layered sample could build 105, and only those up now are drawn (2 to 5 at a time over a simulated day, measured every 30 minutes). The logical graph is built again only when that set changes, and with the same layout the view keeps its zoom.
- **Overrides are Sunstone's own, apart from fixes** (the user's model, for a status dashboard fed by tools that do not always say things as the operations center needs). A fix corrects the documentation and is meant for the source of truth; an override is an exception kept here, never sent anywhere, that outlasts the topology file being replaced. So a fix that no longer applies stops the server, naming it, while an override whose target is gone is kept and says it is not applied, for someone to withdraw. Each is on one object or port, or, as a rule, on everything that matches.
- **A rename changes the name shown, not the key** (the user's choice). A device's or external node's name is the key everything uses: links, live state, history, fixes, and saved handovers. So the views show the new name, and replace it as a whole word in what the server writes (problem titles, findings, events, the handover), while the topology's name stays everywhere underneath, and withdrawing the rename shows everything as it was. A site's name is not its key, so a site renamed is renamed in the topology served. Discovery matches a device's new name and aliases, as it matches its name, host name, and FQDN.
- **Hiding from status is priority `ignored`** (the user's choice), on the link, a port channel's members, the device, every device at a site, or the external node. A device rated ignored now keeps its own going down out of status, problems, Events, and the handover too, but what it cuts off still counts: a site whose WAN router is hidden still reads offline when the router is down, since its access switches are cut off with it.
- **An override the server works from works everything out again,** as a fix does: a lock, a rename, an alias, hiding from status, and the two kinds on a port. Making one takes about 0.33 s on the 3,000-device sample, and the next problems about 0.9 s. Tags, labels, and hiding from the map are only shown, so making one changes the list alone (10 ms). Locks, sites renamed, and hiding from status are made together and the topology validated once, 0.83 s on that sample however many there are, and one at a time only when the topology refuses one.
- **An override expires when next asked for.** There is no timer: each request checks whether one that applies has expired since the documentation was worked out, and works it out again if so. Replaying an earlier moment applies the overrides there are now, as it applies today's expectations.
- **A fix leaves an override's value out of the documentation.** A fix changes only a link's ends and what it shows, so a lock on the link as discovery saw it does not go into the change set with it.
- **A rule is an override on everything that matches now** (the user's model for 33). It matches when the documentation is worked out, so a device added by the next import is in it, and the server says what each applies on (`matches`); the views apply a rule's tags, labels, hiding, and locks there from that list, as if each were an override on the object, and never match patterns themselves. A tag rule over the 5,806 internal links of the 3,000-device sample takes 0.04 s; hiding its 2,696 access switches from status 0.83 s, the one validation every lock and hiding already shares. `GET /api/overrides` with that rule is 232 KB before compression.
- **Rules never chain, and the object's own override wins** (the user's choices). A rule sees the topology as fixes and overrides on single objects leave it (their locks, tags, and new names), never what another rule adds, so the order rules were made in never changes what they match. Where an object has one of a kind at a time, its own override comes first, then the newest rule; details say "overridden here" of the rest. Tags from several add up.
- **Wildcards, not regular expressions** (the user's choice): `*` and `?`, whole value, ignoring case, any of a test's patterns, every test given. A region takes in the regions inside it, as the Logical view's scope does.
- **A rule on ports is found in the neighbor tables.** No list has every port a device has, so a rule's interface patterns are matched against what each run reports. Ignoring a neighbor drops its rows on the port and its own rows about the port, as an override on one port does; the second also covers a device the rule is on that does not answer, whose cable only the neighbor reports (iad-gsw-01's in the layered sample). One device on each port takes no name, as no one name fits every port: the rows give it.
- **The preview compares the latest run again** with the rule added, without keeping it: 0.48 s for a rule on the access switches' port 48 in the 3,000-device sample, which sets aside its 5 daisy chains. It is how `*/0/48` with any neighbor shows that it would also set aside the layered sample's real uplink finding at iad-gsw-01 Gi0/0/48, which `Gi1/0/48` with `*-acc-*` leaves.
- **Discovery offers a rule only for what ignoring settles:** a cable no one documented, or a neighbor not in the topology, on the same port of two or more devices with one role, one offer for each kind: in the 3,000-device sample, 5 daisy chains and 3 lab switches are all on access switches' Gi1/0/48, and one offer for both would ignore any neighbor there, lab switches plugged in too. A link on another port is to be fixed, not ignored, so it offers none. The neighbor pattern is the names seen, with the parts that differ, numbers, and the device's site code as `*`: `*-acc-*` for access switches chained to each other, `lab-sw-*` for the lab switches.
- **The simulator has IP phones that say they are a bridge too,** two in the small and layered samples and five in the large one, as some phones do over LLDP: discovery takes them for network equipment ("Unknown neighbor SEP0040…"), and one rule on every access switch's ports, ignoring `SEP*`, settles them.
- **The simulator has a renamed switch and an inline WAN optimizer** in every sample, one of each, as it has one of each kind of drift: a switch whose LLDP still sends its old hostname, without a management address, beside CDP's new one; and a WAN optimizer between a WAN edge router and the core that answers LLDP itself while CDP passes through. Each is a device on another's port that is not in the topology, so discovery offers no fix for it: an alias, one device on the port, or ignoring the neighbor settles it.
- **One page, prerendered with relative paths,** so the same build works at a site's root and under any path a reverse proxy gives it. SvelteKit writes a fallback page with paths from the root, so the single page is prerendered as an empty shell instead; it finds its files and the API (`api/...`) relative to itself, and SvelteKit works out the base from where the browser loaded it. A Playwright test plays a proxy at `/sunstone/` and fails if the page asks for anything outside it.
- **The app is given its clock.** `create_app` takes `now`, a function that says what time it is, as the updater does, and the monitor and the discovery log take it from there; left out, it is the real time. The simulated network takes devices down by the hour, and their discovery findings with them, so tests that name a finding failed at some hours: five backend tests, in about a quarter of the day's quarter hours. Those tests now give the app a clock that starts at a fixed quiet moment and ticks. Chosen over a time-travel library in the tests, which adds a dependency, and over a state source with everything up, which hides the simulated cabling one test relies on (the owner, 2026-12-03).
- **One master time zone for every time shown** (the owner, 2026-12-10). Sunstone shows every time in one zone, the `time_zone` setting: America/New_York unless an organization sets another. hirdir has the same setting, with the same name and default, and the tools that work together should be set to one zone. The server keeps and sends every time in UTC. The browser shows each in the zone shown, never in its own zone, so two people who name a time mean the same moment. Times are on the 24-hour clock, and graphs, the time slider, and a time in full name their zone. A site's own `time_zone` is information only: its panel shows the local time there, for the operator who calls the site. Events, problems, and graphs keep to the master zone. On-call rotations and shift changes keep a zone of their own, since it says when turns and shifts change. One that names none takes the master zone; before 0.14.0 it took UTC. A view can show another zone for a while, to check business hours at a site: the selected site's, or another zone the sites use. The page's address keeps the choice, so a shared link shows the same times, and a visit without it starts on the master zone. A time typed into a form is read in the zone shown, named beside the field, so what someone types is what they see. The handover and incident messages are written in the master zone and name it, since they are read outside Sunstone.
- **The shared names, and no old ones** (the owner, 2026-12-16: breaking changes are fine). Sunstone takes the field names it shares with hirdir and vakr (SI-02, SI-03, and SI-05, below). It reads no old name: the loader refuses `lat`, `lon`, `provider`, `circuit_id`, and `enterprise_cid` as it refuses any unknown key, and nothing saved is converted. The proposal was to read the old names for one release, as netops-contract's D-05 said until 2026-12-20. A topology, an on-call directory, a saved handover, or a saved fix with an old name stops the server, and `sunstone check` names the file. A saved override or rule that locks an old field is not applied, and says why: "No field lat".
- **A site needs no coordinates** (the owner, 2026-12-16, for SI-02). Inventories often hold a site's address without its coordinates, so `latitude` and `longitude` are optional. A US site without them is placed by its ZIP code, else its city and state, else its state, from the US Census Bureau's 2025 gazetteer files, which the package carries: no service is asked, no key is needed, and the answer is the same every time. The files are public and cover the US only, so an address elsewhere gives no position. A position found this way is approximate, and the API and the site's details say what it came from. A site with no position goes on a small ring in the middle of the others, marked "Needs location", rather than off the map as SI-09 proposed: the operator sees what is missing. The simulator puts such a site at the mean of the others' positions, for its round-trip times.
- **Positions online, asked by the server, and off by default** (the owner, 2026-12-16). An approximate position is the middle of a ZIP code at best, so a site's details can look its address up online. There are two services: the US Census Bureau's geocoder, for US addresses, with no key; and a Nominatim server, OpenStreetMap's or the organization's own, for any country. When both are on, the Census Bureau's takes the US addresses and Nominatim the rest. Both stay off until the settings turn them on, since each sends a site's address outside. Sunstone's server asks, never the browser, through self-update's HTTP code, so its proxy and trusted CAs apply. It keeps Nominatim's usage policy: one request a second at most, a User-Agent that names Sunstone, and the credit shown. A position found is saved as two overrides, of the site's latitude and longitude, made in one request, together or not at all, so a site with no coordinates takes both. It is never written into the topology, which is the source's to keep.
- **Discovery matches a neighbor by name, host name, and FQDN** (the owner, 2026-12-16, for SI-02). A device names itself over LLDP and CDP by its host name, often with its domain, and that need not be the name the topology gives it. hirdir holds both, so a device takes `hostname` and `fqdn` too. Discovery matches a neighbor's name against each device's name, host name, and FQDN, ignoring case, before it tries the short form (no domain, no NX-OS serial). The short form is matched against those, and against the short form of each device's host name and FQDN, so `core-a.example.com` finds the device whose FQDN is `core-a.dal.example.net`. A short form that two devices share matches neither. The loader refuses two devices that share any of these, so a name seen never fits two devices. The simulator sends a device's FQDN where it adds a domain.

## Proposed: working with hirdir and vakr

Proposed on 2026-11-26. SI-02, SI-03 and SI-05 are built in 0.15.0, with the owner's
answers of 2026-12-16. SI-01 and SI-09 are built in milestone 37. The others are not
built yet: they are working answers for the owner to confirm or correct. hirdir is the owner's inventory, the source of truth for places,
devices, the catalog of models, people and circuits. vakr is the owner's monitor, the
source of what is seen. [Integrations](https://github.com/robert-patrick-texas/hirdir/blob/main/docs/integrations.md),
on hirdir's site, says how the three fit together: who owns each fact, the keys and the
field names they share, and how data moves between them. The roadmap's "hirdir and vakr"
section lists each proposal below.

**Settled on 2026-12-12 (the owner).** The projects share records as a **bundle**: one
JSON file in a versioned format, which the owner of the records writes and the others
read. No project reads another's API for its inventory. The format, its checker, and the
decisions that bind every project (D-01 and on, some still open) are in a repository
of their own,
[netops-contract](https://github.com/robert-patrick-texas/netops-contract). The field
names in SI-02, SI-03 and SI-05 are agreed, and built in 0.15.0. The proposals below say
what each decision changes here.

The owner, on 2026-11-26: "The goal is to shape these projects to move toward one
another to enable integration and move to common approaches where it makes sense,
ultimately toward a common reference keys for a device, a site, an operator. Circuit ID
in all its forms should be shared across each project, carrier/provider circuit ID,
enterprise circuit ID, same fields with same content across the tools/projects."

- **SI-01. hirdir's HID is the key, beside the name.** Built in milestone 37, with
  SI-09, as follows.
  - **The key.** Regions, sites, locations, devices and transports that are hirdir
    carrier networks take an optional `hid`: the record's HID in hirdir, a lower-case
    UUIDv7. A device takes its site's as `site_hid`. A circuit takes `circuit_hid` and
    `carrier_hid`, and each of its other carriers a `carrier_hid`. The loader refuses an
    HID on two records, of any kind, and a `site_hid` that is not the `hid` of the
    device's site. A lock of a device's site moves its `site_hid` with it. Groups take
    no `hid` yet: Sunstone has no group record until SI-06.
  - **Saved state.** Saved state keys a record by its `hid` where it has one, else by its
    name or site code. That holds for overrides and rules, maintenance windows,
    acknowledgements and pages, fixes and expected findings, the problems of incidents
    and the targets of the timeline entries kept with them, and saved layouts. The rest
    of Sunstone still names a device by its name: each store writes keys and reads
    names. A device renamed in hirdir keeps all of it. Problem ids of a device use its
    key.
  - **Keys from before move when read.** A name moves to the record's `hid` once it has
    one, and so does a link id saved by 0.15.0, also on a link that only an accepted fix
    moved or added. The file takes the new form at its next save; nothing is converted
    at startup. A key that a record holds now never moves to another record.
  - **Not keyed.** A saved handover stays as it was at its shift change: it is the
    record of one shift. Discovery findings that name a device (`silent:`, `seen:`,
    `undocumented:`, `unknown-device:`) still use its name, so an expected mark on one
    is lost when hirdir renames the device.
  - **Link ids** (D-12, agreed by the owner on 2026-12-12). A link's id is made of each
    end's device key (the `hid` where there is one, else the name) and its port in the
    form of SI-05. A transport end is keyed by the transport's key too, and an external
    end by its name. Every link id changes form, also without an `hid`, because ports
    are compared in one form: `r1:Te1/0/1` becomes `r1:tengigabitethernet1/0/1`. A page
    link copied before keeps its place, but drops its link selections.
  - **Without an `hid`**, a record keeps today's keys, so a hand-written topology works
    as it does now. A record that is matched to another tool's holds that tool's own `id`
    in `external_ids`, so Sunstone and vakr can work together without hirdir (D-02).
    Not built yet.
  - **A replaced device** (D-03). hirdir gives new hardware a new HID, and the bundle
    lists the old one in `replaces`. The import copies it, and saved state moves from the
    old HID to the new one.
  - **The first match** (D-07). The first import beside a topology file with devices and
    sites written by hand proposes a match for each, by name, host name, FQDN, address
    (`mgmt_ip`) and site code, ignoring case. It writes them to `<name>.matches.yaml`,
    each with the fields of the hand-written record that matched. Only a record with an
    HID of the right form is proposed. One that is not unique is named there, and not
    proposed. A person deletes a wrong line and sets `confirmed: true`. The server then
    moves what was saved under each hand-written name to its HID, also when that HID is
    later replaced. No later import proposes again, but `sunstone check` and each later
    import warn while the file is not confirmed. One HID matched twice is refused.
  - **The rename decision changes.** "A rename changes the name shown, not the key" now
    says: the key is the `hid` where there is one, and an override's rename is still
    only a name shown.
- **SI-02. Fields Sunstone shares with hirdir take hirdir's names.** Built in 0.15.0, with
  the owner's answers of 2026-12-16.
  - **Sites.** `lat` and `lon` became `latitude` and `longitude`. They are optional, and
    a site gives both or neither. A site takes hirdir's address fields: `address1`,
    `address2`, `city`, `state`, `postal_code` and `country`. A site's `time_zone`,
    an IANA name, is built in 0.14.0 as information: its panel shows the local time
    there. It does not set the zone of the site's maintenance windows: those, like every
    typed time, are read in the zone shown.
  - **Positions.** A US site without coordinates is placed by its ZIP code, else its city
    and state, else its state, from the US Census Bureau's 2025 gazetteer files in the
    package. A site with no position goes on a ring on the map, marked "Needs location".
    Two online services can find a site's position, both off by default: the Census
    Bureau's geocoder and a Nominatim server. Sunstone's server asks them, and a position
    found is saved as an override.
  - **Devices.** A device takes `hostname` and `fqdn`. Discovery matches a neighbor by a
    device's name, host name or FQDN, ignoring case, then by their short forms, and no
    two devices may share one.
    `mgmt_ip` stays Sunstone's own, to be filled from hirdir's primary management
    address. A device's `site` stays a site code: `site_hid` waits for SI-01, as every
    HID does.
  - **Old names.** None is read, and nothing saved is converted (the owner, 2026-12-16:
    breaking changes are fine). The proposal was to read them for one release, with
    `sunstone check` naming each to rename (netops-contract's D-05). This holds for
    SI-03 too.
- **SI-03. A circuit has hirdir's fields, the same as vakr's.** Built in 0.15.0, with the
  owner's answers of 2026-12-16.
  - **The block.** A circuit, on a link, port channel, tunnel or fabric, holds:
    - `carrier`, the primary carrier, which it needs, and `carrier_circuit_id`;
    - `enterprise_circuit_id`;
    - `circuit_type`, from hirdir's list;
    - `carriers`, a list of the other carriers, each with `carrier`, `role`
      (netops-contract's `local_exchange`, `cross_connect`, `last_mile` or `other`),
      `side` (`a`, `z` or none) and `carrier_circuit_id`;
    - `port_mbps`, `down_mbps` and `up_mbps`, in Mb/s, with at most two decimals as
      written (netops-contract's D-18). A circuit's rates have no side (D-19):
      `down_mbps` is what the interface at each end receives, `up_mbps` what it sends.
  - **Three ID fields, one value each.** `enterprise_cid` is gone. A circuit's own ID is
    its `enterprise_circuit_id`, our own cable's is the link's `cable_id`, and a port
    channel's, tunnel's or fabric's is its `enterprise_id`. `circuit_id` became
    `carrier_circuit_id`. Each ID is one value, so the `{a, z}` form is gone, and with it
    the rule that blanked the Z side into a shared transport. An ID that belongs to one
    side alone goes in `carriers` with its `side`. The owner confirmed on 2026-11-26 that
    `enterprise_circuit_id` is one value for the whole circuit, and named the carrier's
    `carrier_circuit_id`: "id is the value not number".
  - **The carrier.** `provider` became `carrier` wherever it meant a circuit's or a
    transport's carrier: a transport's `carrier`, on-call's `carriers[].carrier` and a
    route's `carriers`, the `carrier` kind of a "what if" and of a shared risk, and
    `fail=carrier:NAME` in the page's address. The value `provider` of a link's
    `neighbors`, the provider's equipment, stays.
  - **Every carrier on a circuit fails with it.** A "what if" of a carrier, and a shared
    risk, take every circuit the carrier is on: as the primary carrier, or in
    `carriers`. A circuit's details offer "What if X fails?" for each of its carriers.
    On-call routes and carriers' contacts stay on the primary carrier.
  - **Rates.** A load is a percentage of the circuit's rate that way, not of the port's
    speed (netops-contract's D-06): at each end, `down_mbps` for what it receives and
    `up_mbps` for what it sends (D-19), where the circuit gives one. The state source works the percentage out; Sunstone works
    none out from a speed, so the simulator is as it was.
  - **What stays Sunstone's.** `type` (`carrier`, `cross-connect`), `service` and
    `technology` stay, until hirdir holds them.
  - **References.** A resource's `circuits` name a circuit by `enterprise_circuit_id`, and
    by `circuit_hid` once SI-01 is built.
  - **Not built.** `circuit_hid` and `carrier_hid` wait for SI-01. The segments of a
    circuit, in the order of its path, wait for hirdir's P-348: until then `carriers` is
    a list in no order, and each ID stands alone.
  - **A transport from a carrier network** in hirdir carries that network's `hid` and
    `carrier`.
- **SI-04. A device's model and type come from hirdir's catalog.**
  - **The fields.** A device takes `catalog_entry_hid`, `vendor`, `kind`, `type` and
    `function`. It takes `pid`, `model_name` and `platform` since 0.16.0, as hirdir
    names them, and `sunstone import` copies them (the owner, 2026-12-20). Sunstone's
    `platform` held the model until then. It is now the operating system family, such as
    `cisco_ios` (netops-contract's D-10), and an external node takes the three fields too.
  - **The role.** `role` (`wan-edge`, `core`, `distribution`, `access`) is worked out
    from hirdir's `function`, by a table in the settings file: `core` is core,
    `aggregation` is distribution, `edge` is wan-edge, `access` is access. `sunstone
    check` names any function the table does not map. A device's own `role` still wins.
  - **Uses.** Rules and search match on `type` and `function` too, as they match on
    `pid`, `model_name` and `platform` since 0.16.0, and a device's icon follows its
    `type`.
  - **The lists of types and functions** are hirdir's, and a site may change them, so
    Sunstone does not hard-code them.
- **SI-05. Port names are compared by one rule, hirdir's (its P-331).** Built in 0.15.0.
  - **The rule.** Spaces are taken out, the name is in lower case, and a short form of a
    type is written out in full from one table, with no prefix guessing: `Tw` and `Twe`
    are two types. The table and its test vectors are `contract/interface-names.json` in
    netops-contract. The package carries a copy, with netops-contract's licence beside it
    (D-14), and Sunstone's tests run every vector whose forms are not proposed. A form the
    file marks as proposed, such as `Et`, is not used until it is checked against names
    from real devices (D-08).
  - **Where it applies.** One function, `name_key` in `ports.py`, gives that form. The
    server's live state (problems and status), discovery, fixes, overrides and the
    loader's checks compare ports only through it, so one port written two ways on a
    device is an error, as two links on one port are. The topology
    keeps each name as it was written, and the discovery simulator still writes short
    names, as devices do. The page still matches a live reading to its link by the
    port's name as written, as the live state simulator writes it. vakr's readings
    (SI-08) need the page to follow the rule too.
  - **Why.** Discovery read short port names and live state did not, so vakr's
    `Gi1/0/1` would have missed a link end written `GigabitEthernet1/0/1`.
- **SI-06. Stacks, clusters and controller domains, from hirdir's device groups.**
  - **The list.** A `groups` list holds `hid`, `name`, `type` (`stack`, `cluster`,
    `controller_domain`, `custom`), `managed_as`, `expected_members`, and `members`, each
    with `hid`, `name`, `role`, `position`, `serial_number` and `pid`.
  - **A stack** is one device whose `hid` is the group's. Its panel lists the members.
    With vakr's report, it shows which switch is master, which members are ready, and
    whether it has fewer members than expected.
  - **A cluster** depends on `managed_as`:
    - `one`: one device.
    - `members`: the members are devices inside a frame named for the cluster. The frame
      is a backdrop, as site frames are. It reads degraded while a member is down, and
      failed when all of them are. Impact is still worked out from paths.
    - `members_and_cluster`: the same frame, with its state taken from the cluster's own
      address.
  - **A controller domain.** The controller is a device, and its endpoints are counted at
    each site rather than drawn.
  - **A custom group** becomes a tag on its members.
  - **In the hierarchy view**, a cluster's members are placed side by side in their row,
    as redundant pairs are.
- **SI-07. Operators and on-call, from hirdir.**
  - **Operators.** A device, a site and a circuit take `operator_hid` and `operator`
    (the label), and on-call routes match on `operators`.
  - **People and teams.** On-call people take `contact_hid` and teams `owner_hid`, so
    that names and numbers can later come from hirdir's contacts.
  - **Carriers.** The support desks of carriers come with the circuit, from hirdir's
    vendor contacts.
- **SI-08. Live state from vakr, with the sources set in the settings file.**
  - **A vakr `StateSource`.**
    - **Snapshots** come from vakr's devices and interfaces. `in_util` and `out_util`
      become `in_pct` and `out_pct`, with `stale` and missing values kept. vakr's
      reachability from each position becomes `DeviceState.reachability`. vakr gives both
      in the shared format.
    - **What a percentage is of** (D-06). It is of the circuit's rate in that direction,
      not of the port's speed. vakr sends the rate it used with each one, and where that
      came from: the circuit, an override, or the port.
    - **History** comes from vakr's history routes.
    - **Events** come from vakr's events feed once it exists. Until then they are worked
      out from one snapshot to the next.
    - **Matching.** Devices are matched by `hid`, and ports by SI-05.
  - **Configuration.** The settings file names each source, its address and a file
    holding its token. Sunstone's server reads from the sources, never the browser.
  - **The token.** vakr's integration reader (vakr's ADR-037), and never a kiosk token,
    which has the operator role (D-09). SI-08 waits until vakr has built the reader.
- **SI-09. The topology in two parts: what is generated from hirdir, and Sunstone's own.**
  Built in milestone 37, with SI-01, as follows.
  - **The source is a bundle** (D-01), and not hirdir's API: built on hirdir 0.9.27's
    (contract 1.1.0). `sunstone import` reads any full bundle of contract 1.x. It checks
    `contract` and `contract_version`, and refuses a bundle of changes. It does not
    check the bundle against netops-contract's schema, which would need a new dependency;
    vakr's reader does not either.
  - **The generated part.** The import writes `<name>.source.yaml`, holding:
    - regions, sites with a code (D-13), their locations, and devices, each with its
      `hid`. A device's `mgmt_ip` is its primary management address;
    - each circuit as WAN links, from each device on its A side that has a port: to the
      device on its Z side, into the carrier network it ends in, or to an external node of
      kind `partner` named by the Z side's note (the owner confirmed it, 2026-12-20). Between two devices only the A side's
      `device_id` is drawn, to the Z side's, since the bundle does not pair the other
      devices. The import names each other device it leaves off, with its circuit (the
      owner, 2026-12-19); pairing them waits for a change of the shared format;
    - carrier networks, as transports: `internet` where no carrier runs one or an
      Internet circuit ends in it, else `private-wan`.

    A link's speed is the circuit's `port_mbps` rounded up, else its higher rate, else
    1000 Mb/s. The import names each circuit drawn at 1000 Mb/s for want of a speed, and
    `sunstone check` warns of each: "No speed in hirdir: drawn at 1000 Mb/s" (the owner,
    2026-12-19). Rates are copied as hirdir gives them (D-19). Groups (SI-06) and operators
    (SI-07) are not taken: Sunstone has no record for them yet.
  - **Roles,** until SI-04 puts the table in the settings: hirdir's function `core` makes
    core, `aggregation` distribution, and `edge` or `wan` wan-edge (the owner confirmed
    `wan`, 2026-12-20). Any other function,
    or none, makes access, and the import says so.
  - **Names that repeat.** A location whose name repeats at its site, or a region whose
    name repeats, is named by its path from the top, such as `Building B / Floor 1`. Two
    devices with one name are refused.
  - **Sunstone's own part** keeps cables and LAN links, networks and layers, expected
    neighbours, resources and priorities. The loader joins the two parts. Sunstone's
    part refers to the records of the generated part, and never defines them again: a
    region, site, location, device, transport or external node in both is refused by
    name. Without a topology file, the generated part is the whole topology.
  - **Sites without coordinates** are placed as SI-02 places them since 0.15.0: by their
    address where it gives a position, else on a ring on the map, marked "Needs
    location". They show in every other view.
  - **What hirdir's intent does.** A device in `maintenance` or `disabled` takes
    `priority: ignored`. A device in `ping` counts as usual (the owner, 2026-12-18), and
    takes `ping_only: true`: it gives no port readings, and the page shows its links as
    not monitored, not as without data. Drafts are left out. A record with
    `record_status` or `admin_state` `retired` ends.
  - **What is missing from a bundle** is not taken as deleted. Only a tombstone, or a
    record marked retired, ends a record. The import keeps and names each record that the
    last import wrote and this bundle leaves out. A kept record that names a site,
    region, location, device or carrier network that is gone is left out, and named.
  - **Site codes** (D-13). hirdir shares only the sites that have a code.
  - **Checked first.** The import loads the new part with Sunstone's own part, as the
    server would, and writes it only if it loads, whole: a starting server never reads
    half a file. A refusal names each problem on a line of its own, and so does
    `sunstone check`. A file the import cannot write is named, with why.
  - **Who reads it.** Each file the import writes takes the topology file's group and
    mode, so the service reads it as it reads that file, whatever the umask of the
    person who imports. Without a topology file it takes group `sunstone` and mode
    0640, as the package installs one. Only root sets the group.
  - **Changes.** A new generated part is taken at a restart, as a new topology file is
    today.
  - **The package** puts the sample network in place only where no generated part is.
  - **Time zones** (proposed on 2026-12-10). Each site's `time_zone` comes from hirdir
    with the site. The generated part keeps where it came from in `bundle`, and
    `sunstone check` warns when hirdir's `time_zone` setting differs from Sunstone's,
    since the two should show every time in one zone.
- **SI-10. A fix to something hirdir owns goes back as a file.**
  - **Circuits.** A fix to a circuit link, such as its ends or its port, is written as a
    hirdir import file: the devices of the circuit, with their interfaces. A person
    previews and applies it in hirdir. Sunstone has no sign-in, so it never writes to
    hirdir with an account of its own.
  - **Cables.** A fix to a cable stays in Sunstone's own part, since hirdir holds no
    cables for now.
- **What the shared format holds for these proposals** (D-16). Carrier networks, for the
  transports of SI-03 and SI-09; every device on a side of a circuit; a model's `kind` and
  `type` (SI-04); and the members of a stack, with their roles and positions (SI-06).
  hirdir's catalog comes in the bundle (D-21, hirdir P-391); Sunstone passes it over
  until SI-04.
- **What it does not hold:**
  - what vakr sees of a stack's members, such as which switch is master now (SI-06). It
    comes with vakr's ADR-038;
  - people and support desks (SI-07). They stay out on purpose, since they are personal
    data.
- **Samples stay Sunstone's.** Tests of the integration use one fictional network shared
  by the three projects, with reserved addresses and `.example` names. Sunstone's own
  samples, which use real city names and coordinates, are not that network.
