<!--
@component
The app: header of one row with view switch, live state, problems, search,
and handover, and the rest under its More menu; the current view, the legend,
the details panel for whatever is selected, a side panel of maintenance
windows and who is on call, and with live state, a time slider over the
last day and problems and events in the side panel too. The address bar always holds a link to
what is on screen, and opening such a link shows it again; going somewhere
new (another view, selection, path, or problem) adds a step that Back
returns from. Every command has a place in search and most have a key;
`?` lists them. In wall display mode, the wall's bar and captions take the
place of the controls. The shift handover covers everything while it is
open, and leaves it as it was when it closes. Every time shows in the
master zone, unless the view picks another, which the header then shows.
-->
<script lang="ts">
	import '../app.css';
	import { onMount, untrack } from 'svelte';
	import { pushState, replaceState } from '$app/navigation';
	import { asset } from '$app/paths';
	import {
		fetchProblems,
		fetchWhatIf,
		type NetworkImpact,
		type ResourceImpact,
		type Problem,
		type ProblemSpan
	} from '#lib/api/analysis.ts';
	import { fetchRisks, type RiskReport } from '#lib/api/risks.ts';
	import { fetchStatus, type StatusReport } from '#lib/api/status.ts';
	import { fetchChanges, type Change } from '#lib/api/changes.ts';
	import { fetchDiscovery, type Comparison } from '#lib/api/discovery.ts';
	import { fetchOnCall, fetchOwnership, type OnCall, type Ownership } from '#lib/api/oncall.ts';
	import { fetchWindows, type Window } from '#lib/api/operations.ts';
	import { fetchHandovers, type HandoverSummary } from '#lib/api/handover.ts';
	import { fetchIncidents, type IncidentSummary } from '#lib/api/incidents.ts';
	import { fetchEvents, fetchState, type EventLog } from '#lib/api/state.ts';
	import { fetchTimeZone } from '#lib/api/time-zone.ts';
	import { fetchTopology } from '#lib/api/topology.ts';
	import { fetchOverrides } from '#lib/api/overrides.ts';
	import { onReload, overrides, signature } from '#lib/overrides.svelte.ts';
	import OverridesPanel from '#lib/OverridesPanel.svelte';
	import { available, COMMANDS, commandFor, type CommandId } from '#lib/commands.ts';
	import DetailsPanel from '#lib/DetailsPanel.svelte';
	import DiscoveryPanel from '#lib/DiscoveryPanel.svelte';
	import { startPerf, timed, timedAsync } from '#lib/perf.ts';
	import PerfPanel from '#lib/PerfPanel.svelte';
	import EventsPanel from '#lib/EventsPanel.svelte';
	import GeoView from '#lib/geo/GeoView.svelte';
	import { needingLocation } from '#lib/geo/geojson.ts';
	import { toSign } from '#lib/handover.ts';
	import HandoverReport from '#lib/HandoverReport.svelte';
	import HierarchyView from '#lib/hierarchy/HierarchyView.svelte';
	import IncidentReport from '#lib/IncidentReport.svelte';
	import type { Impact } from '#lib/impact.ts';
	import TopologyView from '#lib/topo/TopologyView.svelte';
	import LogicalView from '#lib/logical/LogicalView.svelte';
	import NetworkMenu from '#lib/NetworkMenu.svelte';
	import Legend from '#lib/Legend.svelte';
	import { phaseOf } from '#lib/maintenance.ts';
	import MaintenancePanel from '#lib/MaintenancePanel.svelte';
	import MoreMenu from '#lib/MoreMenu.svelte';
	import OnCallPanel from '#lib/OnCallPanel.svelte';
	import { indexState, type LiveIndex } from '#lib/live.ts';
	import { shortestPaths } from '#lib/paths.ts';
	import { stepEarlier, stepLater, type Span } from '#lib/history.ts';
	import { stepProblem } from '#lib/problem-kinds.ts';
	import { scopeOf } from '#lib/scope.ts';
	import ProblemsPanel from '#lib/ProblemsPanel.svelte';
	import { loadRecent, saveRecent, withRecent } from '#lib/recent.ts';
	import SearchBox from '#lib/SearchBox.svelte';
	import ShortcutsHelp from '#lib/ShortcutsHelp.svelte';
	import {
		addFailure,
		clearPath,
		expandedSites,
		fromLink,
		isPhysical,
		select,
		showNeighborhood,
		showProblem,
		startPath,
		topo,
		ui,
		type AnySelection,
		type Selection,
		type View
	} from '#lib/state.svelte.ts';
	import { COLOR } from '#lib/theme.svelte.ts';
	import { clock, spelledZone, zoneLabel, zones } from '#lib/time.svelte.ts';
	import Timeline from '#lib/Timeline.svelte';
	import { compareNatural, indexTopology, plural, type TopologyIndex } from '#lib/topology.ts';
	import {
		DEFAULT_HANDOVER_H,
		fromQuery,
		movesOn,
		OPENING,
		readable,
		toQuery,
		type Shared
	} from '#lib/url.ts';
	import WallDisplay from '#lib/WallDisplay.svelte';
	import ZoneChooser from '#lib/ZoneChooser.svelte';
	import { onMaster, viewZone } from '#lib/zones.ts';

	// Small networks open fully expanded in the hierarchy; larger ones start as one box per site.
	const EXPAND_ALL_UP_TO = 400;
	const VIEWS: { id: View; label: string }[] = [
		{ id: 'geo', label: 'Geographic' },
		{ id: 'hierarchy', label: 'Hierarchy' },
		{ id: 'topology', label: 'Topology' },
		{ id: 'logical', label: 'Logical' }
	];

	const POLL_MS = 10_000;
	// Sources report history in 5-minute steps, so the event log changes no faster.
	const EVENTS_POLL_MS = 60_000;
	// Maintenance windows change when someone plans one, so check now and then.
	const WINDOWS_POLL_MS = 60_000;
	// Shifts change hands on the hour at most; covers when someone adds one.
	const ONCALL_POLL_MS = 60_000;
	// Discovery runs every 15 minutes.
	const DISCOVERY_POLL_MS = 5 * 60_000;
	// While the server is still comparing the day's runs, as just after a change.
	const HISTORY_WAIT_MS = 3_000;
	// The documentation changes when someone accepts a fix, so check now and then.
	const CHANGES_POLL_MS = 60_000;
	// Handovers are saved when shifts change, and signed for once.
	const HANDOVERS_POLL_MS = 60_000;
	// Incidents change when someone opens one or adds to it.
	const INCIDENTS_POLL_MS = 60_000;
	// While the time slider is dragged, wait for it to settle before fetching.
	const REPLAY_WAIT_MS = 200;
	// How far back sources keep history, for stepping back before the events arrive.
	const DAY_MS = 24 * 60 * 60_000;

	let index = $state.raw<TopologyIndex | null>(null);
	let live = $state.raw<LiveIndex | null>(null);
	let liveProblem = $state<string | null>(null);
	let events = $state.raw<EventLog | null>(null);
	let eventsProblem = $state<string | null>(null);
	let windows = $state.raw<Window[]>([]);
	let windowsProblem = $state<string | null>(null);
	let oncall = $state.raw<OnCall | null>(null);
	/** The handover the shift on now took over with, while no one has signed for it. */
	let unsigned = $state.raw<HandoverSummary | null>(null);
	let incidents = $state.raw<IncidentSummary[]>([]);
	let oncallProblem = $state<string | null>(null);
	let ownership = $state.raw<Ownership | null>(null);
	let comparison = $state.raw<Comparison | null>(null);
	let discoveryProblem = $state<string | null>(null);
	/** Fixes accepted into the documentation, newest first, as of the topology shown. */
	let changes = $state.raw<Change[]>([]);
	/** Bumped to fetch live state and events again at once, after planned work changes. */
	let refresh = $state(0);
	/** Overrides and rules applying now, for the tab. */
	const applying = $derived(
		[...overrides.list, ...overrides.rules].filter((o) => o.state === 'active').length
	);
	const coming = $derived(windows.filter((w) => phaseOf(w, Date.now()) !== 'ended').length);
	const path = $derived(index && ui.path ? shortestPaths(index, ui.path.from, ui.path.to) : null);
	// Problems come with each snapshot, found once on the server for every viewer.
	let problems = $state.raw<Problem[]>([]);
	/** The time the problems' starts are told in. */
	let problemSpan = $state.raw<ProblemSpan | null>(null);
	/** Every network's status, while live state is shown. */
	let status = $state.raw<StatusReport | null>(null);
	let whatIf = $state.raw<Impact | null>(null);
	/** What the "what if" failures do to the whole network and each named network. */
	let whatIfNetworks = $state.raw<NetworkImpact[]>([]);
	/** The resources the "what if" failures change. */
	let whatIfResources = $state.raw<ResourceImpact[]>([]);
	let whatIfProblem = $state<string | null>(null);
	/** Each named network's shared risks, for the network as documented or,
	 * while live state is shown, on top of what is down in it. */
	let risks = $state.raw<RiskReport | null>(null);
	const focused = $derived(problems.find((p) => p.id === ui.problem) ?? null);
	// Problems someone is on, or that planned work accounts for, are handled.
	const unhandled = $derived(problems.filter((p) => !p.ack && p.planned.length === 0).length);
	const networkSize = $derived(
		index
			? [
					plural(index.topology.sites.length, 'site'),
					plural(index.topology.devices.length, 'device'),
					plural(index.topology.links.length, 'link')
				].join(' · ')
			: ''
	);
	// A path, when shown, takes the place of an impact, and either of discovery.
	const impact = $derived.by(() => {
		if (!index || path || ui.pathFrom) return null;
		return ui.whatIf.length === 0 ? (focused?.impact ?? null) : whatIf;
	});
	const drift = $derived(ui.discovery && !path && !ui.pathFrom && !impact ? comparison : null);
	let problem = $state<string | null>(null);
	let showPerf = $state(false);
	let copied = $state<string | null>(null);
	let helpOpen = $state(false);
	let searchBox = $state<ReturnType<typeof SearchBox>>();
	let moreMenu = $state<ReturnType<typeof MoreMenu>>();
	let problemsButton = $state<HTMLButtonElement>();
	/** Whether the side panel's list is one of live state's own, which the header's Problems opens. */
	const onProblems = $derived(ui.sideTab === 'problems' || ui.sideTab === 'events');
	let themeMenu = $state<HTMLElement>();
	/** What this browser looked at recently, newest first. */
	let recent = $state(loadRecent());
	const context = $derived({
		selection: ui.selection,
		live: ui.live,
		replaying: ui.at !== null,
		problems: problems.length,
		storage: !window.theme.blocked
	});
	// Search offers every command that can run now, except going to search itself.
	const ready = $derived(COMMANDS.filter((c) => c.id !== 'search' && available(c, context)));

	onMount(async () => {
		if (new URLSearchParams(location.search).has('perf')) {
			startPerf();
			showPerf = true;
		}
		try {
			// Before the topology, so a change accepted in between shows as one to fetch.
			changes = await fetchChanges();
			({ overrides: overrides.list, rules: overrides.rules } = await fetchOverrides());
			const [topology, master] = await Promise.all([
				fetchTopology(),
				// Without it, times show in the default master zone.
				fetchTimeZone().catch((e: unknown) => console.warn('No master zone', e))
			]);
			if (master) {
				const standard = spelledZone(master);
				if (standard) zones.master = standard;
				else console.warn('Master zone unknown to this browser', master);
			}
			if (topology.devices.length <= EXPAND_ALL_UP_TO) {
				for (const site of topology.sites) expandedSites.add(site.code);
			}
			const built = indexTopology(topology);
			// Before the views open, so they open on what the link shows.
			openLink(fromQuery(new URLSearchParams(location.search), built));
			index = built;
		} catch (e) {
			problem = e instanceof Error ? e.message : String(e);
		}
	});

	/** Show what a link asks for; anything it leaves out stays as it is. */
	function openLink(found: Partial<Shared>): void {
		if (found.topo) Object.assign(topo, found.topo);
		if (found.expanded) {
			expandedSites.clear();
			for (const code of found.expanded) expandedSites.add(code);
		}
		if (found.view) ui.view = found.view;
		if (found.selection !== undefined) ui.selection = found.selection;
		if (found.networks !== undefined) ui.networks = found.networks;
		if (found.path !== undefined) ui.path = found.path;
		if (found.whatIf) ui.whatIf = found.whatIf;
		if (found.live !== undefined) {
			ui.live = found.live;
			ui.at = found.at ?? null;
			ui.problem = found.problem ?? null;
		}
		if (found.zone !== undefined) zones.view = viewZone(found.zone);
		if (found.camera) fromLink.camera = found.camera;
		if (found.discovery !== undefined) ui.discovery = found.discovery;
		if (found.handover !== undefined) ui.handover = found.handover;
		if (found.incident !== undefined) ui.incident = found.incident;
		if (found.wall !== undefined) {
			ui.wall.on = found.wall !== null;
			if (found.wall) ui.wall.dwell = found.wall.dwell;
		}
	}

	/** What is on screen, as a link carries it. */
	function onScreen(): Shared {
		return {
			view: ui.view,
			selection: ui.selection ? $state.snapshot(ui.selection) : null,
			networks: [...ui.networks],
			live: ui.live,
			at: ui.at,
			zone: zones.view && zoneLabel(zones.view),
			path: ui.path ? { ...ui.path } : null,
			whatIf: $state.snapshot(ui.whatIf),
			problem: ui.problem,
			topo: { ...$state.snapshot(topo) },
			expanded: [...expandedSites].sort(compareNatural),
			camera: ui.camera,
			wall: ui.wall.on ? { dwell: ui.wall.dwell } : null,
			discovery: ui.discovery,
			handover: ui.handover,
			incident: ui.incident
		};
	}

	// What the address bar last showed; not reactive.
	let shown: Shared | null = null;

	// Keep the address bar a link to what is on screen. Going somewhere new
	// adds a step to the browser's history, so Back returns from it; anything
	// else updates the current step. The wall moves on by itself, so it never adds steps.
	$effect(() => {
		if (!index) return;
		const shared = onScreen();
		const step = shown !== null && !ui.wall.on && movesOn(shown, shared);
		shown = shared;
		// ?perf is for measuring, not for sharing, but keep it while measuring.
		const parts = [readable(toQuery(shared, index)), showPerf ? 'perf' : ''].filter(Boolean);
		const search = parts.length ? `?${parts.join('&')}` : '';
		if (search === location.search) return;
		if (step) pushState(`${location.pathname}${search}`, {});
		else replaceState(`${location.pathname}${search}`, {});
	});

	/** Back or Forward: show the step gone to, as a link would. */
	function onPopState(): void {
		if (!index) return;
		const found = fromQuery(new URLSearchParams(location.search), index);
		ui.pathFrom = null;
		openLink({ ...OPENING, ...found });
		// Go back to where the map was, or else to what was selected.
		if (found.camera) {
			fromLink.camera = found.camera;
			ui.cameraRequest++;
		} else if (found.selection) ui.focusRequest++;
		shown = onScreen();
	}

	// Remember what was looked at, for search to offer again.
	$effect(() => {
		const selection = ui.selection;
		if (!selection || ui.wall.on) return;
		untrack(() => {
			recent = withRecent(recent, $state.snapshot(selection));
			saveRecent(recent);
		});
	});

	function forgetRecent(): void {
		recent = [];
		saveRecent(recent);
	}

	// The wall stays dark, whatever theme is chosen. Untracked: what restyles
	// itself reads the theme in the same call, and must not run this again.
	$effect(() => {
		if (!ui.wall.on) return;
		untrack(() => window.theme.hold('dark'));
		return () => window.theme.release();
	});

	// The wall shows live state as it is now, and nothing else.
	$effect(() => {
		if (!ui.wall.on) return;
		ui.live = true;
		ui.at = null;
		ui.whatIf = [];
		clearPath();
	});

	async function copyLink(): Promise<void> {
		try {
			await navigator.clipboard.writeText(location.href);
			copied = 'Link copied';
		} catch {
			// Clipboards need a secure page and permission; the address bar always works.
			copied = 'Copy it from the address bar';
		}
		setTimeout(() => (copied = null), 2500);
	}

	function enterWall(): void {
		ui.wall.on = true;
		document.documentElement.requestFullscreen().catch((e: unknown) => {
			// Refused (some browsers, kiosks); the wall still fills the window.
			console.warn('Full screen refused', e);
		});
	}

	// While live state is on, fetch it now and every POLL_MS; or, while
	// replaying an earlier moment, fetch that moment once.
	$effect(() => {
		if (!ui.live) {
			live = null;
			problems = [];
			status = null;
			liveProblem = null;
			ui.problem = null;
			ui.at = null;
			return;
		}
		const at = ui.at;
		void refresh;
		let stopped = false;
		const load = async () => {
			try {
				const state = await timedAsync('live fetch', () => fetchState(at ?? undefined));
				const [found, report] = await timedAsync('problems fetch', () =>
					Promise.all([fetchProblems(state.generated_at), fetchStatus(state.generated_at)])
				);
				if (stopped) return;
				const pingOnly = index?.topology.devices.filter((d) => d.ping_only).map((d) => d.name);
				live = timed('live index', () => indexState(state, pingOnly));
				({ problems, span: problemSpan } = found);
				status = report;
				liveProblem = null;
			} catch (e) {
				if (!stopped) liveProblem = e instanceof Error ? e.message : String(e);
			}
		};
		if (at) {
			const wait = setTimeout(load, REPLAY_WAIT_MS);
			return () => {
				stopped = true;
				clearTimeout(wait);
			};
		}
		void load();
		const timer = setInterval(load, POLL_MS);
		return () => {
			stopped = true;
			clearInterval(timer);
		};
	});

	// What the "what if" failures would do, asked again when they or the live state change.
	$effect(() => {
		const failures = $state.snapshot(ui.whatIf);
		const at = live?.state.generated_at ?? null;
		if (failures.length === 0) {
			whatIf = null;
			whatIfNetworks = [];
			whatIfResources = [];
			whatIfProblem = null;
			return;
		}
		let stopped = false;
		timedAsync('what if', () => fetchWhatIf(failures, at)).then(
			(answer) => {
				if (stopped) return;
				whatIf = answer.impact;
				whatIfNetworks = answer.networks;
				whatIfResources = answer.resources;
				whatIfProblem = null;
			},
			(e: unknown) => {
				if (!stopped) whatIfProblem = e instanceof Error ? e.message : String(e);
			}
		);
		return () => {
			stopped = true;
		};
	});

	// Shared risks follow the documentation, and while live state is shown,
	// what is down in it: asked again whenever either changes.
	$effect(() => {
		if (!index) return;
		const at = live?.state.generated_at;
		let stopped = false;
		fetchRisks(at).then(
			(found) => {
				if (!stopped) risks = found;
			},
			// Without them, details just leave shared risk out.
			(e: unknown) => console.warn('Could not fetch shared risks', e)
		);
		return () => {
			stopped = true;
		};
	});

	// The last day's events, for the time slider and the events list.
	$effect(() => {
		if (!ui.live) {
			events = null;
			eventsProblem = null;
			return;
		}
		void refresh;
		let stopped = false;
		const load = async () => {
			try {
				const log = await timedAsync('events fetch', fetchEvents);
				if (stopped) return;
				events = log;
				eventsProblem = null;
			} catch (e) {
				if (!stopped) eventsProblem = e instanceof Error ? e.message : String(e);
			}
		};
		void load();
		const timer = setInterval(load, EVENTS_POLL_MS);
		return () => {
			stopped = true;
			clearInterval(timer);
		};
	});

	async function loadWindows(): Promise<void> {
		try {
			windows = await fetchWindows();
			windowsProblem = null;
		} catch (e) {
			windowsProblem = e instanceof Error ? e.message : String(e);
		}
	}

	onMount(() => {
		void loadWindows();
		const timer = setInterval(loadWindows, WINDOWS_POLL_MS);
		return () => clearInterval(timer);
	});

	// Who owns what changes only with the documentation.
	async function loadOwnership(): Promise<void> {
		try {
			ownership = await fetchOwnership();
		} catch (e) {
			// Without a directory there is no one to route to; the on-call list says why.
			console.warn('No ownership', e);
		}
	}

	onMount(() => void loadOwnership());

	/**
	 * Show the documentation as it is now, if the fixes accepted into it
	 * are not the ones shown: the topology again, every view redrawn from
	 * it, and everything that follows it fetched again.
	 *
	 * @param target - What to select and bring into view once it is shown.
	 */
	async function loadChanges(target: Selection | null = null): Promise<void> {
		try {
			const found = await fetchChanges();
			const ids = (list: Change[], links: boolean) =>
				list
					.filter((c) => !links || c.fix.kind !== 'expect')
					.map((c) => c.id)
					.join();
			// Marking a finding expected changes no link, so only discovery follows it.
			if (ids(found, true) !== ids(changes, true)) {
				const built = indexTopology(await fetchTopology());
				// Drawn afresh, the map opens on the target, or else stays where it is.
				if (ui.view === 'geo' && !target) fromLink.camera = ui.camera;
				index = built;
				void loadOwnership();
			}
			if (ids(found, false) !== ids(changes, false)) {
				changes = found;
				refresh++;
			}
			if (target) select(target, true);
		} catch (e) {
			console.warn('Could not check the documentation for changes', e);
		}
	}

	onMount(() => {
		const timer = setInterval(() => void loadChanges(), CHANGES_POLL_MS);
		return () => clearInterval(timer);
	});

	/**
	 * Fetch the overrides again; when one the server applies (a lock, a new
	 * name, hiding from status, the kinds discovery takes) starts or stops
	 * applying, the topology too, every view redrawn from it, and everything
	 * that follows it.
	 */
	async function loadOverrides(): Promise<void> {
		try {
			const found = await fetchOverrides();
			const before = signature(overrides.list, overrides.rules);
			// Every drawing follows the lists, so each is replaced only when it changes.
			if (JSON.stringify(found.overrides) !== JSON.stringify(overrides.list)) {
				overrides.list = found.overrides;
			}
			if (JSON.stringify(found.rules) !== JSON.stringify(overrides.rules)) {
				overrides.rules = found.rules;
			}
			if (index && signature(found.overrides, found.rules) !== before) {
				const built = indexTopology(await fetchTopology());
				if (ui.view === 'geo') fromLink.camera = ui.camera;
				index = built;
				refresh++;
			}
		} catch (e) {
			console.warn('Could not check the overrides', e);
		}
	}

	onReload(loadOverrides);

	onMount(() => {
		const timer = setInterval(() => void loadOverrides(), CHANGES_POLL_MS);
		return () => clearInterval(timer);
	});

	// The discovery run in effect now, checked now and then, or at the moment
	// replayed; and again after planned work changes what is down. Read again
	// soon while the server is still comparing earlier runs, so findings seen
	// earlier come back.
	$effect(() => {
		const at = ui.at;
		void refresh;
		let stopped = false;
		let again: ReturnType<typeof setTimeout> | undefined;
		const load = async () => {
			try {
				const found = await fetchDiscovery(at ?? undefined);
				if (stopped) return;
				comparison = found;
				discoveryProblem = null;
				clearTimeout(again);
				if (found.history_complete === false) again = setTimeout(load, HISTORY_WAIT_MS);
			} catch (e) {
				if (!stopped) discoveryProblem = e instanceof Error ? e.message : String(e);
			}
		};
		if (at) {
			const wait = setTimeout(load, REPLAY_WAIT_MS);
			return () => {
				stopped = true;
				clearTimeout(wait);
				clearTimeout(again);
			};
		}
		void load();
		const timer = setInterval(load, DISCOVERY_POLL_MS);
		return () => {
			stopped = true;
			clearInterval(timer);
			clearTimeout(again);
		};
	});

	// The handover the shift on now took over with, while no one has signed
	// for it; again when the report closes, which may have signed for it.
	$effect(() => {
		void ui.handover;
		let stopped = false;
		const load = () =>
			fetchHandovers().then(
				(list) => {
					if (!stopped) unsigned = toSign(list);
				},
				(e: unknown) => console.warn('Saved handovers unavailable', e)
			);
		void load();
		const timer = setInterval(load, HANDOVERS_POLL_MS);
		return () => {
			stopped = true;
			clearInterval(timer);
		};
	});

	// Every incident, for adding a problem to one; again after a change, and
	// when the incident report closes.
	$effect(() => {
		void refresh;
		void ui.incident;
		let stopped = false;
		const load = () =>
			fetchIncidents().then(
				(list) => {
					if (!stopped) incidents = list.incidents;
				},
				(e: unknown) => console.warn('Incidents unavailable', e)
			);
		void load();
		const timer = setInterval(load, INCIDENTS_POLL_MS);
		return () => {
			stopped = true;
			clearInterval(timer);
		};
	});

	// Who is on call: now, checked now and then, or at the moment replayed.
	$effect(() => {
		const at = ui.at;
		void refresh;
		let stopped = false;
		const load = async () => {
			try {
				const found = await fetchOnCall(at ?? undefined);
				if (stopped) return;
				oncall = found;
				oncallProblem = null;
			} catch (e) {
				if (stopped) return;
				oncall = null;
				oncallProblem = e instanceof Error ? e.message : String(e);
			}
		};
		void load();
		const timer = setInterval(load, ONCALL_POLL_MS);
		return () => {
			stopped = true;
			clearInterval(timer);
		};
	});

	/**
	 * After a window is saved or deleted, a problem acknowledged or paged, or
	 * a shift covered: fetch what changed, and live state too, since the
	 * simulator acts out planned work.
	 */
	function refetch(): void {
		void loadWindows();
		refresh++;
	}

	/** Show a list in the side panel, or hide it if it is showing. */
	function toggleTab(tab: typeof ui.sideTab): void {
		const showing = ui.problemsOpen && ui.sideTab === tab;
		ui.sideTab = tab;
		ui.problemsOpen = !showing;
	}

	/** Close the lists, with the focus on what opens them: the button pressed goes away. */
	function closeLists(): void {
		ui.problemsOpen = false;
		if (problemsButton && onProblems) problemsButton.focus();
		else moreMenu?.focus();
	}

	/** Show the next or previous problem, in the order the list has them. */
	function stepThrough(step: 1 | -1): void {
		const view = index
			? { index, scope: scopeOf(index, ui.networks), by: ui.problemsBy }
			: undefined;
		const next = stepProblem(problems, ui.problem, step, view);
		if (!next) return;
		ui.sideTab = 'problems';
		ui.problemsOpen = true;
		if (ui.problem !== next.id) showProblem(next);
	}

	/** The stretch of time history covers, from the events once they are in. */
	function historySpan(): Span {
		const now = Date.now();
		return (
			events ?? {
				since: new Date(now - DAY_MS).toISOString(),
				until: new Date(now).toISOString()
			}
		);
	}

	/**
	 * Open the theme menu, which puts the focus on its button: the arrow keys go
	 * on into the menu. Once the click that asked for it is over, that is: the
	 * menu closes on any click outside it.
	 */
	function openThemeMenu(): void {
		setTimeout(() => themeMenu?.querySelector('button')?.click());
	}

	/** What each command does. */
	const ACTIONS: Record<CommandId, (selection: AnySelection | null) => void> = {
		search: () => searchBox?.focus(),
		help: () => (helpOpen = true),
		focus: () => ui.focusRequest++,
		fit: () => ui.fitRequest++,
		back: () => window.history.back(),
		forward: () => window.history.forward(),
		// Escape first cancels choosing a path's destination, then clears the selection.
		clear: () => (ui.pathFrom ? (ui.pathFrom = null) : select(null)),
		'view-geo': () => (ui.view = 'geo'),
		'view-hierarchy': () => (ui.view = 'hierarchy'),
		'view-topology': () => (ui.view = 'topology'),
		'view-logical': () => (ui.view = 'logical'),
		neighborhood: (s) => s && isPhysical(s) && showNeighborhood(s),
		'path-from': (s) => s?.kind === 'device' && startPath(s.id),
		'what-if': (s) => s && isPhysical(s) && addFailure(s),
		live: () => (ui.live = !ui.live),
		problems: () => toggleTab('problems'),
		events: () => toggleTab('events'),
		maintenance: () => toggleTab('maintenance'),
		oncall: () => toggleTab('oncall'),
		discovery: () => toggleTab('discovery'),
		overrides: () => toggleTab('overrides'),
		'discovery-map': () => (ui.discovery = !ui.discovery),
		theme: openThemeMenu,
		'next-problem': () => stepThrough(1),
		'previous-problem': () => stepThrough(-1),
		earlier: () => (ui.at = stepEarlier(ui.at, historySpan())),
		later: () => ui.at && (ui.at = stepLater(ui.at, historySpan())),
		now: () => (ui.at = null),
		'copy-link': () => void copyLink(),
		wall: enterWall,
		handover: () => (ui.handover = ui.handover === null ? DEFAULT_HANDOVER_H : null),
		incidents: () => (ui.incident = ui.incident === null ? 0 : null)
	};

	function run(id: CommandId): void {
		ACTIONS[id](ui.selection ? $state.snapshot(ui.selection) : null);
	}

	function onKeydown(e: KeyboardEvent): void {
		// The wall display, the handover, incidents, and the theme menu have keys of their own,
		// and the help is modal.
		if (
			ui.wall.on ||
			ui.handover !== null ||
			ui.incident !== null ||
			helpOpen ||
			themeMenu?.querySelector('[aria-expanded="true"]') ||
			e.defaultPrevented
		)
			return;
		// Keys are for typing while in a box, except Ctrl+K and the like.
		const target = e.target;
		const typing =
			target instanceof HTMLElement &&
			(target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName));
		if (typing && !e.ctrlKey && !e.metaKey) return;
		const command = COMMANDS.find((c) => c.id === commandFor(e));
		if (!command || !available(command, context)) return;
		e.preventDefault();
		run(command.id);
	}
</script>

<svelte:window onkeydown={onKeydown} onpopstate={onPopState} />
{#if showPerf}<PerfPanel />{/if}
<ShortcutsHelp bind:open={helpOpen} />

<div class={['app', { wall: ui.wall.on }]} style:--path={COLOR.path} style:--wan={COLOR.wan}>
	{#if ui.wall.on}
		{#if index}<WallDisplay {index} {problems} {live} {liveProblem} {oncall} {status} />{/if}
	{:else}
		<header class="t-header">
			<h1><img src={asset('favicon.svg')} alt="" width="22" height="22" /><span>Sunstone</span></h1>
			<div class="segmented" role="group" aria-label="View">
				{#each VIEWS as view (view.id)}
					<button aria-pressed={ui.view === view.id} onclick={() => (ui.view = view.id)}>
						{view.label}
					</button>
				{/each}
			</div>
			{#if index && index.topology.networks.length > 0}<NetworkMenu {index} {status} />{/if}
			<button
				class="live"
				aria-pressed={ui.live}
				title="Show device status and link load"
				onclick={() => (ui.live = !ui.live)}
			>
				<span class="pulse" aria-hidden="true"></span>Live
			</button>
			{#if ui.live}
				<span
					class={['live-status', ui.at !== null && 'past t-badge t-attention']}
					aria-live="polite"
				>
					{#if live}
						{live.state.source} · {ui.at ? 'replaying' : 'as of'}
						{clock(live.state.generated_at)}
					{:else}
						{liveProblem ? 'No live state' : 'Loading live state…'}
					{/if}
				</span>
				<button
					bind:this={problemsButton}
					aria-pressed={ui.problemsOpen && onProblems}
					title="Show or hide the problems no one is on yet, and events"
					onclick={() => {
						ui.problemsOpen = !(ui.problemsOpen && onProblems);
						if (!onProblems) ui.sideTab = 'problems';
					}}
				>
					Problems{live ? ` ${unhandled}` : ''}
				</button>
			{/if}
			{#if index && !onMaster()}<ZoneChooser {index} onmaster={() => moreMenu?.focus()} />{/if}
			{#if index}
				<SearchBox
					bind:this={searchBox}
					{index}
					{live}
					{problems}
					{windows}
					{oncall}
					{recent}
					commands={ready}
					oncommand={run}
					onforget={forgetRecent}
				/>
			{/if}
			<button
				title={unsigned
					? `No one has signed for the handover at ${clock(unsigned.until)} yet (h)`
					: 'What the incoming shift needs to know about the last hours (h)'}
				onclick={() => (ui.handover = DEFAULT_HANDOVER_H)}
			>
				Handover{#if unsigned}{' · '}<span class="due-mark t-badge t-attention">to sign</span>{/if}
			</button>
			<MoreMenu bind:this={moreMenu} {index} {coming} oncommand={run} />
			<theme-menu bind:this={themeMenu}></theme-menu>
		</header>
		{#if ui.live && liveProblem}
			<p class="live-problem t-message t-error" role="alert">
				Live state unavailable: {liveProblem}
			</p>
		{/if}
		<!-- The reports have a Copy link of their own, which says so itself. -->
		<div aria-live="polite">
			{#if copied && ui.handover === null && ui.incident === null}
				<p class="copied t-popup">{copied}</p>
			{/if}
		</div>
	{/if}
	{#if ui.live && events && !ui.wall.on}
		<Timeline log={events} {index} />
	{/if}
	<main>
		{#if problem}
			<p class="message">Could not load the topology: {problem}</p>
		{:else if !index}
			<p class="message">Loading topology…</p>
		{:else}
			{#if !ui.wall.on && ui.problemsOpen && (live || (ui.sideTab !== 'problems' && ui.sideTab !== 'events'))}
				<aside class="side" aria-label="Lists">
					<div class="top">
						<div class="segmented tabs" role="tablist" aria-label="List">
							{#if live}
								<button
									role="tab"
									aria-selected={ui.sideTab === 'problems'}
									title="{unhandled} no one is on yet, of {problems.length}"
									onclick={() => (ui.sideTab = 'problems')}
								>
									Problems {unhandled}
								</button>
								<button
									role="tab"
									aria-selected={ui.sideTab === 'events'}
									onclick={() => (ui.sideTab = 'events')}
								>
									Events{events ? ` ${events.events.length}` : ''}
								</button>
							{/if}
							<button
								role="tab"
								aria-selected={ui.sideTab === 'maintenance'}
								onclick={() => (ui.sideTab = 'maintenance')}
							>
								Maintenance{coming ? ` ${coming}` : ''}
							</button>
							<button
								role="tab"
								aria-selected={ui.sideTab === 'oncall'}
								onclick={() => (ui.sideTab = 'oncall')}
							>
								On call
							</button>
							<button
								role="tab"
								aria-selected={ui.sideTab === 'discovery'}
								title="Where discovery and the documentation disagree"
								onclick={() => (ui.sideTab = 'discovery')}
							>
								Discovery{comparison ? ` ${comparison.findings.length}` : ''}
							</button>
							<button
								role="tab"
								aria-selected={ui.sideTab === 'overrides'}
								title="Sunstone's own exceptions to what the topology says"
								onclick={() => (ui.sideTab = 'overrides')}
							>
								Overrides{applying ? ` ${applying}` : ''}
							</button>
						</div>
						<button
							class="close"
							title="Close the lists"
							aria-label="Close the lists"
							onclick={closeLists}
						>
							×
						</button>
					</div>
					<div class="list">
						{#if ui.sideTab === 'overrides'}
							<OverridesPanel {index} />
						{:else if ui.sideTab === 'discovery'}
							<DiscoveryPanel
								{index}
								{comparison}
								problem={discoveryProblem}
								{changes}
								ondocumented={loadChanges}
							/>
						{:else if ui.sideTab === 'oncall'}
							<OnCallPanel {oncall} problem={oncallProblem} {problems} onchange={refetch} />
						{:else if ui.sideTab === 'maintenance'}
							<MaintenancePanel {index} {windows} problem={windowsProblem} onchange={refetch} />
						{:else if ui.sideTab === 'problems'}
							<ProblemsPanel {index} {problems} span={problemSpan} {windows} {oncall} {status} />
						{:else}
							<EventsPanel {index} log={events} problem={eventsProblem} />
						{/if}
					</div>
				</aside>
			{/if}
			<section class="view">
				<!-- Drawn afresh for another view, or when the documentation changes. -->
				{#key index}
					{#key ui.view}
						{#if ui.view === 'geo'}
							<GeoView {index} {path} {impact} {live} {status} discovery={drift} />
						{:else if ui.view === 'hierarchy'}
							<HierarchyView {index} {path} {impact} {live} discovery={drift} />
						{:else if ui.view === 'logical'}
							<LogicalView {index} {path} {impact} {live} {status} />
						{:else}
							<TopologyView {index} {path} {impact} {live} discovery={drift} />
						{/if}
					{/key}
				{/key}
				<Legend
					live={live !== null}
					impact={impact !== null}
					discovery={drift !== null}
					layers={index.topology.networks.length > 0 &&
						(ui.view === 'logical' || ui.networks.length > 0)}
					resources={index.topology.resources.length > 0 &&
						(ui.view === 'geo' || ui.view === 'logical')}
					map={ui.view === 'geo'}
					needsLocation={needingLocation(index)}
					size={ui.wall.on ? '' : networkSize}
				/>
				{#if ui.pathFrom}
					<p class="picking t-popup" aria-live="polite">
						Choose the destination for a path from <strong>{ui.pathFrom}</strong>: click a device or
						search. Esc cancels.
					</p>
				{/if}
			</section>
			{#if !ui.wall.on}
				<DetailsPanel
					{index}
					{path}
					{impact}
					problem={focused}
					span={problemSpan}
					{whatIfNetworks}
					{whatIfResources}
					{whatIfProblem}
					{risks}
					{windows}
					onchange={refetch}
					{live}
					{oncall}
					{ownership}
					{comparison}
					{changes}
					{incidents}
					{status}
				/>
			{/if}
		{/if}
	</main>
	{#if ui.handover !== null && !ui.wall.on && index}
		<HandoverReport shown={ui.handover} {copied} oncopy={copyLink} {index} />
	{/if}
	{#if ui.incident !== null && !ui.wall.on && index}
		<IncidentReport shown={ui.incident} {copied} oncopy={copyLink} />
	{/if}
</div>

<style>
	.app {
		display: flex;
		flex-direction: column;
		height: 100%;
	}
	header {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 6px 8px;
		padding: 6px 12px;
	}
	/* One row on a laptop and wider: what has room to give narrows instead. Below that a
	   replayed moment and another zone leave it no room, and the bar wraps. */
	@media (min-width: 1240px) {
		header {
			flex-wrap: nowrap;
		}
	}
	header > :global(*) {
		flex: none;
	}
	/* Search narrows first, then the name goes, whole, onto a line that does not show. */
	h1 {
		/* A few pixels more than the name needs in any theme, so it does not go for want of one. */
		flex: 0 1000 106px;
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 0 8px;
		min-width: 22px;
		height: 24px;
		margin: 0;
		overflow: hidden;
		font-size: 17px;
		font-weight: 600;
		line-height: 24px;
	}
	.live {
		display: inline-flex;
		align-items: center;
		gap: 6px;
	}
	.pulse {
		width: 8px;
		height: 8px;
		border-radius: 50%;
		background: currentColor;
	}
	.live[aria-pressed='true'] .pulse {
		animation: pulse 2s ease-in-out infinite;
	}
	@keyframes pulse {
		50% {
			opacity: 0.3;
		}
	}
	@media (prefers-reduced-motion: reduce) {
		.live[aria-pressed='true'] .pulse {
			animation: none;
		}
	}
	/* The moment shows whole: the names of the networks chosen narrow before it. */
	.live-status {
		font-size: 12px;
		white-space: nowrap;
	}
	.live-problem {
		margin: 0;
		padding: 4px 14px;
		font-size: 13px;
	}
	.copied {
		position: fixed;
		top: 56px;
		right: 12px;
		z-index: 25;
		margin: 0;
		padding: 6px 12px;
	}
	.live-status:not(.past) {
		color: var(--ink-muted);
	}
	.live-status.past {
		padding: 0 6px;
	}
	/* The tabs stay in sight: only the list under them scrolls. */
	.side {
		flex: none;
		display: flex;
		flex-direction: column;
		width: min(330px, 30vw);
		background: var(--surface);
		border-right: 1px solid var(--border);
		padding: 10px 0 0 10px;
		font-size: 13px;
	}
	.list {
		flex: 1;
		min-height: 0;
		overflow-y: auto;
		padding: 0 10px 10px 0;
	}
	/* So low, as when zoomed in, the tabs would leave no room: all of it scrolls. */
	@media (max-height: 480px) {
		.side {
			display: block;
			overflow-y: auto;
		}
		.list {
			overflow: visible;
		}
	}
	.top {
		display: flex;
		align-items: flex-start;
		margin: 0 4px 8px 0;
	}
	.tabs {
		flex: 1;
		flex-wrap: wrap;
	}
	.close {
		padding: 0 6px;
		border: none;
		background: none;
		color: var(--ink-muted);
		font-size: 20px;
	}
	.close:hover {
		color: var(--ink);
	}
	.tabs button {
		flex: 1 1 auto;
		padding: 4px 6px;
		white-space: nowrap;
	}
	header button {
		white-space: nowrap;
	}
	header .segmented button {
		padding: 4px 8px;
	}
	.due-mark {
		padding: 0 5px;
	}
	main {
		display: flex;
		flex: 1;
		min-height: 0;
	}
	.view {
		position: relative;
		flex: 1;
		min-width: 0;
		/* clip, not hidden: a hidden overflow can still be scrolled, for example
		   by focusing a field in a popover that pokes past the edge. */
		overflow: clip;
	}
	.picking {
		position: absolute;
		bottom: 56px;
		left: 50%;
		transform: translateX(-50%);
		margin: 0;
		padding: 8px 14px;
		border-color: var(--path);
	}
	.message {
		padding: 24px;
		color: var(--ink-muted);
	}
</style>
