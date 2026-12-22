<!--
@component
Details of something layered over the links, or beyond them: a named
network (what it rides, what rides it, its shared risks, sites, tunnels, and
fabrics), a transport and the circuits into it, an external node and what
reaches it, a tunnel's two ends and the risks it shares, a fabric's members,
a tenant's networks and nodes, or a resource's members and the resources it
is part of.
What is outside the boundary says so. With live state, a network's status:
operational, degraded, or offline, why, what is degraded beneath it, and
its regions, sites, and locations that are not operational; a tunnel's
state; a fabric's tunnels down and those built spoke to spoke now; which of
the circuits, tunnels, and members listed are down; and a resource's status,
why, and each member's.
Names are links that select and bring that item into view, by the names they
go by here; a network can be shown in every view from here. All but a tenant
list their overrides, to make, renew, or withdraw them, and say what they
do, as the details panel does.
-->
<script lang="ts">
	import type { Snippet } from 'svelte';
	import { riskFailure, riskItemName, riskSummary } from './across.ts';
	import ConnectionFacts from './ConnectionFacts.svelte';
	import { TRANSPORT_KIND, transportService } from './connections.ts';
	import type { Comparison } from './api/discovery.ts';
	import { TUNNEL_CHECK_DETAIL, TUNNEL_CHECK_LABEL } from './discovery.ts';
	import type { Risk, RiskReport } from './api/risks.ts';
	import type { Fabric, Link } from './api/topology.ts';
	import { carried, fabricTunnels, layersOf, onDemand } from './layers.ts';
	import OverridesFor, { facts, locked, overridden } from './OverridesFor.svelte';
	import { hiddenFromStatus, named, shown, target } from './overrides.svelte.ts';
	import { PRIORITY_LABEL } from './priorities.ts';
	import { membersOf, resourcesHolding, resourceStatus, type Member } from './resources.ts';
	import type { StatusReport } from './api/status.ts';
	import { tunnelName } from './history.ts';
	import {
		deviceHealth,
		HEALTH_LABEL,
		linkLive,
		type DeviceHealth,
		type LiveIndex
	} from './live.ts';
	import { STATUS_GLYPH, STATUS_LABEL, statusInk, statusOf, statusWord } from './status.ts';
	import {
		checkImpact,
		select,
		showNetwork,
		ui,
		type AnySelection,
		type LayerSelection
	} from './state.svelte.ts';
	import { term } from './terms.ts';
	import { depthColor, HEALTH_GLYPH, HEALTH_INK } from './theme.svelte.ts';
	import { clock } from './time.svelte.ts';
	import {
		cidOf,
		compareNatural,
		formatSpeed,
		nodeKey,
		plural,
		shortInterface,
		siteOf,
		type TopologyIndex
	} from './topology.ts';

	const {
		index,
		selection,
		live,
		status = null,
		risks = null,
		comparison = null
	}: {
		index: TopologyIndex;
		selection: LayerSelection;
		live: LiveIndex | null;
		/** Every network's status, while live state is shown. */
		status?: StatusReport | null;
		/** Each named network's shared risks. */
		risks?: RiskReport | null;
		/** Discovery in effect, while it is shown. */
		comparison?: Comparison | null;
	} = $props();

	/** Shared risks listed before "Show all", and items named in one risk. */
	const RISKS_SHOWN = 6;
	const ITEMS_NAMED = 3;
	/** The network whose shared risks are all listed. */
	let allRisksOf = $state<string | null>(null);
	const allRisks = $derived(allRisksOf === selection.id);

	/** Tunnels the source reports for a fabric, by state. */
	function fabricLive(name: string): { down: string[]; built: string[] } {
		const mine = [...(live?.tunnels.values() ?? [])].filter((t) => t.tunnel.startsWith(`${name}:`));
		return {
			down: mine.filter((t) => t.status === 'down').map((t) => t.tunnel),
			built: mine.filter((t) => t.dynamic && t.status === 'up').map((t) => t.tunnel)
		};
	}

	const layers = $derived(layersOf(index));
	const SHAPE: Record<Fabric['shape'], string> = {
		'hub-spoke': 'Hubs and spokes',
		'hub-spoke-dynamic': 'Hubs and spokes, spoke to spoke on demand',
		'full-mesh': 'Full mesh',
		group: 'Group: members reach each other directly, without tunnels'
	};

	function follow(e: MouseEvent, target: AnySelection): void {
		e.stopPropagation();
		select(target, true);
	}

	function sitesOf(devices: Iterable<string>): string[] {
		return [...new Set([...devices].map((d) => siteOf(index, d)))].sort(compareNatural);
	}

	/** Whether a network is shown in every view now. */
	const inViews = (name: string) => ui.networks.includes(name);

	function toggleShown(name: string): void {
		ui.networks = inViews(name) ? ui.networks.filter((n) => n !== name) : [...ui.networks, name];
	}

	/** What kind of thing a resource's member is. */
	function memberKind(m: Member): string {
		return m.kind === 'circuit'
			? 'Circuit'
			: m.kind === 'resource'
				? 'Resource'
				: term(index, m.kind);
	}

	/** What choosing a resource's member selects: a circuit's link, or the member itself. */
	function memberTarget(m: Member): AnySelection | null {
		if (m.kind === 'circuit') return m.link ? { kind: 'links', ids: [m.link.id] } : null;
		return { kind: m.kind, id: m.name };
	}

	/** A circuit's health, in the words of a device's. */
	function circuitHealth(live: LiveIndex, link: Link): DeviceHealth {
		const { health } = linkLive(live, link);
		return health === 'ok' ? 'up' : health;
	}
</script>

{#snippet networkLink(name: string)}
	<button class="link" onclick={(e) => follow(e, { kind: 'network', id: name })}>
		<span class="dot" style:--depth={depthColor(layers.slices.get(name)?.depth ?? 0)}></span>{name}
	</button>
{/snippet}

{#snippet deviceLink(name: string)}
	<button class="link" onclick={(e) => follow(e, { kind: 'device', id: name })}>
		{shown(name)}
	</button>
{/snippet}

{#snippet siteLink(code: string)}
	<button class="link" onclick={(e) => follow(e, { kind: 'site', id: code })}>{code}</button>
{/snippet}

{#snippet externalLink(name: string)}
	<button class="link" onclick={(e) => follow(e, { kind: 'external', id: name })}>
		{shown(name)}
	</button>
{/snippet}

{#snippet resourceLink(name: string)}
	<button class="link" onclick={(e) => follow(e, { kind: 'resource', id: name })}>{name}</button>
{/snippet}

{#snippet list(names: string[], render: Snippet<[string]>)}
	{#each names as name, i (name)}{i > 0 ? ', ' : ''}{@render render(name)}{/each}
{/snippet}

{#snippet riskItems(risk: Risk)}
	{#each risk.items.slice(0, ITEMS_NAMED) as item, i (item.kind + item.id)}{i > 0
			? ', '
			: ''}{#if item.kind === 'device'}{@render deviceLink(
				item.id
			)}{:else if item.kind === 'link'}<button
				class="link"
				onclick={(e) => follow(e, { kind: 'links', ids: [item.id] })}
			>
				{riskItemName(index, item)}
			</button>{:else}{item.id}{/if}{/each}{#if risk.items.length > ITEMS_NAMED}<span class="muted">
			{` and ${risk.items.length - ITEMS_NAMED} more`}
		</span>{/if}
{/snippet}

<!-- How one row of a list is now: a mark and a word. -->
{#snippet nowCell(health: DeviceHealth, word: string = HEALTH_LABEL[health])}
	<td style:color={health === 'up' ? undefined : HEALTH_INK[health]}>
		{#if HEALTH_GLYPH[health]}<b aria-hidden="true">{HEALTH_GLYPH[health]}</b>{'\xa0'}{/if}{word}
	</td>
{/snippet}

{#snippet tunnelNow(live: LiveIndex, name: string)}
	{const now = $derived(live.tunnels.get(name))}
	{#if now}{@render nowCell(now.status)}{:else}{@render nowCell('unmonitored', 'Not reported')}{/if}
{/snippet}

{#snippet boundary(outside: boolean)}
	<span class={['tag', { outside }]}>
		{outside ? 'Outside the boundary' : 'Inside the boundary'}
	</span>
{/snippet}

{#snippet sites(codes: string[])}
	<h3>Sites ({codes.length})</h3>
	<p class="wrap">
		{#each codes as code, i (code)}{i > 0 ? ' ' : ''}{@render siteLink(code)}{/each}
	</p>
{/snippet}

{#if selection.kind === 'network'}
	{const network = $derived(index.networks.get(selection.id))}
	{const slice = $derived(layers.slices.get(selection.id))}
	{#if network && slice}
		{const of = $derived(target('network', network.name))}
		<p class="kind">{term(index, 'network')}</p>
		<h2>
			<span class="dot" style:--depth={depthColor(slice.depth)}></span>{network.name}
		</h2>
		{@render overridden(of)}
		<p>{@render boundary(network.boundary === 'outside')}</p>
		{#if network.description}<p class="muted">
				{network.description}
				{@render locked(of, 'description')}
			</p>{/if}
		{#if statusOf(status, network.name)}
			{const now = $derived(statusOf(status, network.name)!)}
			<p class="now" style:--c={statusInk(now.status)}>
				<i aria-hidden="true">{STATUS_GLYPH[now.status]}</i><b>{statusWord(now)}</b>
				<span class="muted">· {now.reached} of {plural(now.sites, 'site')} reached</span>
			</p>
			{#each now.reasons as reason (reason)}<p class="reason">{named(reason)}</p>{/each}
			{#each now.caveats as caveat (caveat)}<p class="reason muted">* {named(caveat)}</p>{/each}
			{#if now.groups.length}
				<h3>Not operational ({now.groups.length})</h3>
				<table>
					<tbody>
						{#each now.groups as g (g.kind + g.id)}
							<tr
								onclick={() =>
									g.kind === 'site' ? select({ kind: 'site', id: g.id }, true) : undefined}
							>
								<td>{g.name} <span class="muted">{g.kind}</span></td>
								<td style:color={statusInk(g.status)}>{STATUS_LABEL[g.status]}</td>
								<td class="muted">{named(g.reasons[0] ?? '')}</td>
							</tr>
						{/each}
					</tbody>
				</table>
			{/if}
		{/if}
		<p class="actions">
			<button
				onclick={() =>
					inViews(network.name) ? toggleShown(network.name) : showNetwork(network.name)}
			>
				{inViews(network.name) ? 'Stop showing' : 'Show in every view'}
			</button>
			{#if ui.networks.length > 0 && !inViews(network.name)}
				<button onclick={() => toggleShown(network.name)}>
					Show with {ui.networks.join(', ')}
				</button>
			{/if}
			{#if ui.view !== 'logical'}
				<button
					onclick={() => {
						if (!inViews(network.name)) showNetwork(network.name);
						ui.view = 'logical';
					}}
				>
					Logical view
				</button>
			{/if}
		</p>
		<dl>
			{#if network.tenant}
				<dt>{term(index, 'tenant')}</dt>
				<dd>
					<button
						class="link"
						onclick={(e) => follow(e, { kind: 'tenant', id: network.tenant ?? '' })}
					>
						{network.tenant}
					</button>
					{@render locked(of, 'tenant')}
				</dd>
			{/if}
			<dt>Rides</dt>
			<dd>
				{#if slice.rides.size}{@render list([...slice.rides], networkLink)}{:else}Nothing: these are
					the circuits{/if}
			</dd>
			{#if slice.riders.size}
				<dt>Ridden by</dt>
				<dd>{@render list([...slice.riders].sort(compareNatural), networkLink)}</dd>
			{/if}
			<dt>Has</dt>
			<dd>
				{plural(slice.devices.size, 'device')}, {plural(
					slice.links.size,
					'link'
				)}{#if slice.tunnels.length}, {plural(
						slice.tunnels.length,
						'tunnel'
					)}{/if}{#if slice.fabrics.length}, {plural(slice.fabrics.length, 'fabric')}{/if}
			</dd>
		</dl>
		{@render facts(of, network.tags)}
		{const own = $derived(risks?.networks.find((n) => n.network === network.name))}
		{#if own}
			{const total = $derived(own.risks.length + own.more)}
			<h3>Shared risk{total ? ` (${total})` : ''}</h3>
			{#if total}
				<p class="muted">
					{term(index, 'tunnel', true)} that look like separate paths but fail together: any one of these
					failing alone takes down the {term(index, 'tunnel', true).toLowerCase()} beside it.
				</p>
				{#if risks?.at}
					<p class="muted">
						With what is down at {clock(risks.at)}, only what is still up counts. A new one is a
						risk only because of it, and comes first.
					</p>
				{/if}
				<table class="risks">
					<tbody>
						{#each own.risks.slice(0, allRisks ? undefined : RISKS_SHOWN) as risk (`${risk.new}|${risk.tunnels.join()}|${risk.sites.join()}`)}
							{const first = $derived(risk.items[0])}
							<tr>
								<td>
									{#if risk.new}<span class="tag new">New</span>{' '}{/if}{@render riskItems(risk)}
								</td>
								<td class="muted">{riskSummary(index, risk, own.tunnels)}</td>
								<td class="nowrap">
									{#if first}<button
											class="link"
											aria-label="What if {riskItemName(index, first)} fails"
											onclick={() => checkImpact([riskFailure(first)])}
										>
											What if
										</button>{/if}
								</td>
							</tr>
						{/each}
					</tbody>
				</table>
				{#if !allRisks && own.risks.length > RISKS_SHOWN}
					<p>
						<button class="link" onclick={() => (allRisksOf = network.name)}>
							Show all {total}
						</button>
					</p>
				{:else if own.more}
					<p class="muted">and {own.more} more</p>
				{/if}
			{:else}
				<p class="muted">
					None: no one device, link, or carrier beneath it takes two of its {term(
						index,
						'tunnel',
						true
					).toLowerCase()} at once.
				</p>
			{/if}
		{/if}
		{#if slice.fabrics.length}
			<h3>{term(index, 'fabric', true)}</h3>
			<table>
				<tbody>
					{#each slice.fabrics as f (f.name)}
						<tr onclick={() => select({ kind: 'fabric', id: f.name }, true)}>
							<td>{f.name}</td>
							<td class="muted">{f.technology ?? ''}</td>
							<td class="muted nowrap">{plural(f.members.length, 'member')}</td>
						</tr>
					{/each}
				</tbody>
			</table>
		{/if}
		{#if slice.tunnels.length}
			<h3>{term(index, 'tunnel', true)}</h3>
			<table>
				<thead>
					<tr>
						<th>Name</th><th>Ends</th><th>Over</th>{#if live}<th>Now</th>{/if}
					</tr>
				</thead>
				<tbody>
					{#each slice.tunnels as t (t.name)}
						<tr onclick={() => select({ kind: 'tunnel', id: t.name }, true)}>
							<td>{t.name}</td>
							<td class="mono">
								{siteOf(index, t.a.device)} – {'device' in t.b
									? siteOf(index, t.b.device)
									: shown(t.b.external)}
							</td>
							<td>{t.rides}</td>
							{#if live}{@render tunnelNow(live, t.name)}{/if}
						</tr>
					{/each}
				</tbody>
			</table>
		{/if}
		{const beyond = $derived([...slice.nodes].sort(compareNatural))}
		{#if beyond.length}
			<h3>Beyond the boundary</h3>
			<p class="wrap">
				{#each beyond as key, i (key)}
					{const [kind, name] = $derived([
						key.slice(0, key.indexOf(':')),
						key.slice(key.indexOf(':') + 1)
					])}
					{i > 0 ? ', ' : ''}<button
						class="link"
						onclick={(e) =>
							follow(e, { kind: kind === 'transport' ? 'transport' : 'external', id: name })}
					>
						{kind === 'transport' ? name : shown(name)}
					</button>
				{/each}
			</p>
		{/if}
		{@render sites([...slice.sites].sort(compareNatural))}
		<OverridesFor {of} {index} />
	{/if}
{:else if selection.kind === 'transport'}
	{const transport = $derived(index.transports.get(selection.id))}
	{#if transport}
		{const circuits = $derived(index.linksByNode.get(nodeKey({ transport: transport.name })) ?? [])}
		{const down = $derived(
			live ? circuits.filter((l) => circuitHealth(live, l) === 'down').length : 0
		)}
		{const of = $derived(target('transport', transport.name))}
		<p class="kind">{term(index, 'transport')}</p>
		<h2>{transport.name}</h2>
		{@render overridden(of)}
		<p>
			{@render boundary(true)}
			<span class="tag">{TRANSPORT_KIND[transport.kind]}</span>
			{@render locked(of, 'kind', 'Kind')}
		</p>
		{#if transport.description}<p class="muted">
				{transport.description}
				{@render locked(of, 'description')}
			</p>{/if}
		<dl>
			{#if transport.carrier}<dt>Carrier</dt>
				<dd>{transport.carrier} {@render locked(of, 'carrier')}</dd>{/if}
			{#if transport.service}<dt>Service</dt>
				<dd>
					{transportService(transport)}
					<span class="muted">
						· layer 2: our devices on it see each other{transport.service === 'e-tree'
							? ', leaves only the roots'
							: ''}
					</span>
					{@render locked(of, 'technology', 'Technology')}
				</dd>
			{:else if transport.technology}<dt>Technology</dt>
				<dd>{transport.technology} {@render locked(of, 'technology')}</dd>{/if}
			{#if transport.network}<dt>{term(index, 'network')}</dt>
				<dd>{@render networkLink(transport.network)}</dd>{/if}
			<dt>Circuits</dt>
			<dd>
				{circuits.length} from {plural(sitesOf(circuits.map((l) => l.a.device)).length, 'site')}
				{#if down}<span style:color={HEALTH_INK.down}>· {down} down</span>{/if}
			</dd>
		</dl>
		{@render facts(of, transport.tags)}
		<h3>Circuits</h3>
		<table>
			<thead>
				<tr>
					<th>Device</th><th>Circuit</th>{#if transport.service === 'e-tree'}<th>Role</th>{/if}<th>
						Speed
					</th>{#if live}<th>Now</th>{/if}
				</tr>
			</thead>
			<tbody>
				{#each circuits as link (link.id)}
					<tr onclick={() => select({ kind: 'links', ids: [link.id] }, true)}>
						<td>
							{@render deviceLink(link.a.device)}
							<span class="mono">{shortInterface(link.a.interface)}</span>
						</td>
						<td class="muted">
							{link.circuit ? `${link.circuit.carrier} ${cidOf(link) ?? ''}` : ''}
						</td>
						{#if transport.service === 'e-tree'}<td>
								{'transport' in link.b && link.b.role === 'root' ? 'Root' : 'Leaf'}
							</td>{/if}
						<td>{formatSpeed(link.speed_mbps)}</td>
						{#if live}{@render nowCell(circuitHealth(live, link))}{/if}
					</tr>
				{/each}
			</tbody>
		</table>
		{const services = $derived(
			index.topology.externals.filter((e) => e.reached_over.includes(transport.name))
		)}
		{#if services.length}
			<h3>Reached over it</h3>
			<p class="wrap">
				{@render list(
					services.map((e) => e.name),
					externalLink
				)}
			</p>
		{/if}
		<OverridesFor {of} {index} />
	{/if}
{:else if selection.kind === 'external'}
	{const external = $derived(index.externals.get(selection.id))}
	{#if external}
		{const links = $derived(index.linksByNode.get(nodeKey({ external: external.name })) ?? [])}
		{const tunnels = $derived(
			index.topology.tunnels.filter((t) => 'external' in t.b && t.b.external === external.name)
		)}
		{const of = $derived(target('external', external.name))}
		<p class="kind">
			{term(index, external.kind)} · {term(index, 'external')}
			{@render locked(of, 'kind', 'Kind')}
		</p>
		<h2>{shown(external.name)}</h2>
		{@render overridden(of)}
		<p>{@render boundary(true)}</p>
		<p class="muted">
			{#if external.kind === 'tenant'}
				Run by its {term(index, 'tenant').toLowerCase()}: known from our end only.
			{:else if external.kind === 'partner'}
				Run by the partner: known from our end only.
			{:else}
				A service someone else runs.
			{/if}
		</p>
		{#if external.description}<p class="muted">
				{external.description}
				{@render locked(of, 'description')}
			</p>{/if}
		<dl>
			{#if external.tenant}
				<dt>{term(index, 'tenant')}</dt>
				<dd>
					<button
						class="link"
						onclick={(e) => follow(e, { kind: 'tenant', id: external.tenant ?? '' })}
					>
						{external.tenant}
					</button>
					{@render locked(of, 'tenant')}
				</dd>
			{/if}
			{#if external.network}<dt>{term(index, 'network')}</dt>
				<dd>{@render networkLink(external.network)} {@render locked(of, 'network')}</dd>{/if}
			{#if external.model_name}<dt>Model</dt>
				<dd>{external.model_name} {@render locked(of, 'model_name')}</dd>{/if}
			{#if external.pid}<dt>PID</dt>
				<dd>{external.pid} {@render locked(of, 'pid')}</dd>{/if}
			{#if external.platform}<dt>Platform</dt>
				<dd>{external.platform} {@render locked(of, 'platform')}</dd>{/if}
			{#if external.priority}<dt>Priority</dt>
				<dd>
					{#if hiddenFromStatus(of)}
						Ignored <span class="muted">· hidden from status here</span>
					{:else}
						{PRIORITY_LABEL[external.priority]}
						<span class="muted">· for its cables and circuits without their own</span>
					{/if}
					{@render locked(of, 'priority')}
				</dd>{/if}
			{#if external.reached_over.length}
				<dt>Reached over</dt>
				<dd>
					{#each external.reached_over as t, i (t)}{i > 0 ? ', ' : ''}<button
							class="link"
							onclick={(e) => follow(e, { kind: 'transport', id: t })}
						>
							{t}
						</button>{/each}
				</dd>
			{/if}
		</dl>
		{@render facts(of, external.tags)}
		{#if links.length}
			<h3>Connected at</h3>
			<table>
				<tbody>
					{#each links as link (link.id)}
						<tr onclick={() => select({ kind: 'links', ids: [link.id] }, true)}>
							<td>{@render siteLink(siteOf(index, link.a.device))}</td>
							<td>
								{@render deviceLink(link.a.device)}
								<span class="mono">{shortInterface(link.a.interface)}</span>
							</td>
							<td class="muted">{carried(index, link).join(', ')}</td>
						</tr>
					{/each}
				</tbody>
			</table>
		{/if}
		{#if tunnels.length}
			<h3>{term(index, 'tunnel', true)} to it</h3>
			<table>
				<tbody>
					{#each tunnels as t (t.name)}
						<tr onclick={() => select({ kind: 'tunnel', id: t.name }, true)}>
							<td>{t.name}</td>
							<td>{@render deviceLink(t.a.device)}</td>
							<td class="mono">{'peer' in t.b ? (t.b.peer ?? '') : ''}</td>
							{#if live}{@render tunnelNow(live, t.name)}{/if}
						</tr>
					{/each}
				</tbody>
			</table>
		{/if}
		<OverridesFor {of} {index} />
	{/if}
{:else if selection.kind === 'tunnel'}
	{const tunnel = $derived(index.tunnels.get(selection.id))}
	{#if tunnel}
		{const of = $derived(target('tunnel', tunnel.name))}
		<p class="kind">{term(index, 'tunnel')}</p>
		<h2>{tunnel.name}</h2>
		{@render overridden(of)}
		<dl>
			<dt>{term(index, 'network')}</dt>
			<dd>{@render networkLink(tunnel.network)}</dd>
			<dt>Over</dt>
			<dd>{@render networkLink(tunnel.rides)}</dd>
			{#if tunnel.kind === 'macsec'}<dt>Kind</dt>
				<dd>MACsec <span class="muted">· encrypted on the physical ports</span></dd>
				<dt title="How LLDP and CDP relate to it">Neighbors</dt>
				<dd>
					{#if tunnel.neighbors === 'inside'}Inside it <span class="muted">
							· its far end seen proves the encryption works
						</span>
					{:else if tunnel.neighbors === 'alongside'}Alongside it, in clear <span class="muted">
							· its far end seen proves the circuit, not the encryption
						</span>
					{:else if tunnel.neighbors === 'none'}They do not cross it
					{:else}Not said{/if}
				</dd>{/if}
			{#if tunnel.technology}<dt>Technology</dt>
				<dd>{tunnel.technology} {@render locked(of, 'technology')}</dd>{/if}
			{#if live}
				{const now = $derived(live.tunnels.get(tunnel.name))}
				<dt>Now</dt>
				<dd style:color={now?.status === 'down' ? statusInk('offline') : undefined}>
					{now ? (now.status === 'up' ? 'Up' : 'Down') : 'Not reported'}
				</dd>
			{/if}
		</dl>
		<table>
			<thead>
				<tr>
					<th>End</th><th>{tunnel.kind === 'macsec' ? 'Port' : 'Interface'}</th><th>
						{tunnel.kind === 'macsec' ? '' : 'Source'}
					</th>
				</tr>
			</thead>
			<tbody>
				<tr>
					<td>
						{@render deviceLink(tunnel.a.device)}
						<span class="muted">{siteOf(index, tunnel.a.device)}</span>
					</td>
					<td class="mono">{tunnel.a.interface}</td>
					<td class="mono">{tunnel.a.source ? shortInterface(tunnel.a.source) : ''}</td>
				</tr>
				<tr>
					{#if 'device' in tunnel.b}
						<td>
							{@render deviceLink(tunnel.b.device)}
							<span class="muted">{siteOf(index, tunnel.b.device)}</span>
						</td>
						<td class="mono">{tunnel.b.interface}</td>
						<td class="mono">{tunnel.b.source ? shortInterface(tunnel.b.source) : ''}</td>
					{:else}
						<td>
							{@render externalLink(tunnel.b.external)}
							<span class="tag outside">Run by them</span>
						</td>
						<td class="mono" colspan="2">{tunnel.b.peer ?? ''}</td>
					{/if}
				</tr>
			</tbody>
		</table>
		{@render facts(of, tunnel.tags)}
		<ConnectionFacts {index} item={{ kind: 'tunnel', tunnel }} />
		{const check = $derived(comparison?.tunnels[tunnel.name])}
		{#if comparison && check}
			{const finding = $derived(comparison.findings.find((f) => f.tunnel === tunnel.name))}
			<h3>Discovery</h3>
			<p class={{ finding: check === 'mismatch' || check === 'not-seen' }}>
				<b>{TUNNEL_CHECK_LABEL[check]}</b>
				<span class="muted">
					· {finding
						? named(finding.detail)
						: tunnel.kind === 'macsec' && check === 'confirmed'
							? 'its far end seen inside it, on its port'
							: TUNNEL_CHECK_DETAIL[check]}{check === 'confirmed'
						? ` at ${clock(comparison.at)}`
						: ''}
				</span>
			</p>
		{/if}
		{const shared = $derived(
			(risks?.networks.find((n) => n.network === tunnel.network)?.risks ?? []).filter((r) =>
				r.tunnels.includes(tunnel.name)
			)
		)}
		{#if shared.length}
			<h3>Shared risk ({shared.length})</h3>
			<p class="muted">Each of these failing alone takes it down with others.</p>
			<table class="risks">
				<tbody>
					{#each shared as risk (risk.tunnels.join())}
						{const others = $derived(risk.tunnels.filter((t) => t !== tunnel.name))}
						<tr>
							<td>
								{#if risk.new}<span class="tag new">New</span>{' '}{/if}{@render riskItems(risk)}
							</td>
							<td class="muted">
								with {named(others.slice(0, 2).map(tunnelName).join(', '))}{others.length > 2
									? ` and ${others.length - 2} more`
									: ''}{risk.sites.length ? ` · cuts off ${risk.sites.join(', ')}` : ''}
							</td>
						</tr>
					{/each}
				</tbody>
			</table>
		{/if}
		<OverridesFor {of} {index} />
	{/if}
{:else if selection.kind === 'fabric'}
	{const fabric = $derived(index.fabrics.get(selection.id))}
	{#if fabric}
		{const pairs = $derived(fabricTunnels(fabric).length)}
		{const dynamic = $derived(onDemand(fabric))}
		{const of = $derived(target('fabric', fabric.name))}
		<p class="kind">{term(index, 'fabric')}</p>
		<h2>{fabric.name}</h2>
		{@render overridden(of)}
		<dl>
			<dt>{term(index, 'network')}</dt>
			<dd>{@render networkLink(fabric.network)}</dd>
			<dt>Over</dt>
			<dd>{@render networkLink(fabric.rides)}</dd>
			{#if fabric.technology}<dt>Technology</dt>
				<dd>{fabric.technology} {@render locked(of, 'technology')}</dd>{/if}
			<dt>Shape</dt>
			<dd>{SHAPE[fabric.shape]}</dd>
			<dt>{term(index, 'tunnel', true)}</dt>
			<dd>
				{pairs}{#if dynamic}, and up to {dynamic} more spoke to spoke on demand{/if}
			</dd>
		</dl>
		{@render facts(of, fabric.tags)}
		{#if live}
			{const now = $derived(fabricLive(fabric.name))}
			<p class={{ reason: now.down.length > 0 }}>
				{now.down.length ? `${now.down.length} down` : 'All up'}{dynamic
					? ` · ${now.built.length} spoke to spoke now`
					: ''}
			</p>
			{#each now.down as t (t)}<p class="reason">{named(tunnelName(t))} down</p>{/each}
			{#each now.built as t (t)}<p class="muted">{named(tunnelName(t))}</p>{/each}
		{/if}
		<ConnectionFacts {index} item={{ kind: 'fabric', fabric }} />
		<h3>Members ({fabric.members.length})</h3>
		<table>
			<thead>
				<tr>
					<th>Device</th><th>Site</th><th>Role</th><th>Interface</th>{#if live}<th>Now</th>{/if}
				</tr>
			</thead>
			<tbody>
				{#each fabric.members as m (m.device)}
					<tr onclick={() => select({ kind: 'device', id: m.device }, true)}>
						<td>{@render deviceLink(m.device)}</td>
						<td>{siteOf(index, m.device)}</td>
						<td class={{ hub: m.role === 'hub' }}>{m.role}</td>
						<td class="mono">{m.interface}</td>
						{#if live}{@render nowCell(deviceHealth(live, m.device))}{/if}
					</tr>
				{/each}
			</tbody>
		</table>
		<OverridesFor {of} {index} />
	{/if}
{:else if selection.kind === 'resource'}
	{const resource = $derived(index.resources.get(selection.id))}
	{#if resource}
		{const now = $derived(resourceStatus(status, resource.name))}
		{const members = $derived(membersOf(index, resource))}
		{const partOf = $derived(resourcesHolding(index, { kind: 'resource', id: resource.name }))}
		{const of = $derived(target('resource', resource.name))}
		<p class="kind">Resource</p>
		<h2>{resource.name}</h2>
		{@render overridden(of)}
		{#if resource.description}<p class="muted">
				{resource.description}
				{@render locked(of, 'description')}
			</p>{/if}
		{@render facts(of, resource.tags)}
		{#if now}
			<p class="now" style:--c={statusInk(now.status)}>
				<i aria-hidden="true">{STATUS_GLYPH[now.status]}</i><b>{STATUS_LABEL[now.status]}</b>
			</p>
			{#each now.reasons as reason (reason)}<p class="reason">{named(reason)}</p>{/each}
		{/if}
		{#if partOf.length}
			<dl>
				<dt>Part of</dt>
				<dd>
					{@render list(
						partOf.map((r) => r.name),
						resourceLink
					)}
				</dd>
			</dl>
		{/if}
		<h3>Members ({members.length})</h3>
		<table>
			<thead>
				<tr>
					<th>Kind</th><th>Name</th>{#if now}<th colspan="2">Now</th>{/if}
				</tr>
			</thead>
			<tbody>
				{#each members as m (m.kind + m.name)}
					{const target = $derived(memberTarget(m))}
					{const state = $derived(now?.members.find((x) => x.kind === m.kind && x.name === m.name))}
					<tr onclick={() => target && select(target, true)}>
						<td class="muted">{memberKind(m)}</td>
						<td>
							{#if target}<button class="link" onclick={(e) => follow(e, target)}>
									{m.name}
								</button>{:else}{m.name}{/if}
						</td>
						{#if now}
							<td class="nowrap" style:color={state ? statusInk(state.status) : undefined}>
								{state ? STATUS_LABEL[state.status] : ''}
							</td>
							<td class="muted">{named(state?.reason ?? '')}</td>
						{/if}
					</tr>
				{/each}
			</tbody>
		</table>
		<OverridesFor {of} {index} />
	{/if}
{:else}
	{const tenant = $derived(index.tenants.get(selection.id))}
	{#if tenant}
		{const networks = $derived(index.topology.networks.filter((n) => n.tenant === tenant.name))}
		{const nodes = $derived(index.topology.externals.filter((e) => e.tenant === tenant.name))}
		<p class="kind">{term(index, 'tenant')}</p>
		<h2>{tenant.name}</h2>
		{#if tenant.description}<p class="muted">{tenant.description}</p>{/if}
		{#if networks.length}
			<h3>{term(index, 'network', true)}</h3>
			<p>
				{@render list(
					networks.map((n) => n.name),
					networkLink
				)}
			</p>
		{/if}
		{#if nodes.length}
			<h3>Its nodes ({nodes.length})</h3>
			<table>
				<tbody>
					{#each nodes as e (e.name)}
						{const at = $derived(index.linksByNode.get(nodeKey({ external: e.name }))?.[0])}
						<tr onclick={() => select({ kind: 'external', id: e.name }, true)}>
							<td>{shown(e.name)}</td>
							<td class="muted">{e.model_name ?? e.pid ?? ''}</td>
							<td>
								{#if at}{@render siteLink(siteOf(index, at.a.device))}{/if}
							</td>
						</tr>
					{/each}
				</tbody>
			</table>
		{/if}
	{/if}
{/if}

<style>
	/* As discovery's own findings in the details panel. */
	.finding {
		padding-left: 8px;
		border-left: 3px solid var(--edge-attention);
	}
	h2 {
		margin: 0 24px 6px 0;
		font-size: 17px;
		word-break: break-all;
	}
	h3 {
		margin: 16px 0 6px;
		font-size: 13px;
		color: var(--ink-muted);
		text-transform: uppercase;
		letter-spacing: 0.04em;
	}
	p {
		margin: 4px 0;
	}
	.kind {
		color: var(--ink-muted);
		font-size: 12px;
	}
	dl {
		display: grid;
		grid-template-columns: max-content 1fr;
		gap: 2px 12px;
		margin: 8px 0;
	}
	dt {
		color: var(--ink-muted);
	}
	dd {
		margin: 0;
	}
	table {
		width: 100%;
		border-collapse: collapse;
	}
	th {
		text-align: left;
		padding: 3px 4px;
	}
	td {
		padding: 3px 4px;
		vertical-align: top;
	}
	tbody tr:hover {
		cursor: pointer;
	}
	.mono {
		font-family: var(--font-mono);
		font-size: 12px;
	}
	.muted {
		color: var(--ink-muted);
	}
	.nowrap {
		white-space: nowrap;
	}
	.wrap {
		line-height: 1.7;
	}
	.tag {
		font-size: 10px;
		padding: 0 4px;
		border-radius: var(--radius-small);
		background: var(--surface-alt);
		border: 1px solid var(--border);
		color: var(--ink-muted);
		margin-right: 4px;
	}
	.tag.outside {
		border-style: dashed;
		border-color: var(--edge-neutral);
	}
	.tag.new {
		border-color: var(--series-in);
		color: var(--ink);
	}
	.dot {
		display: inline-block;
		width: 8px;
		height: 8px;
		border-radius: 50%;
		background: var(--depth);
		margin-right: 5px;
	}
	.hub {
		font-weight: 600;
	}
	.now {
		display: flex;
		align-items: baseline;
		gap: 5px;
		color: var(--c);
	}
	.now i {
		font-style: normal;
		font-weight: 700;
	}
	.reason {
		font-size: 12px;
	}
	.actions {
		display: flex;
		flex-wrap: wrap;
		gap: 6px;
		margin: 10px 0;
	}
	.actions button {
		white-space: nowrap;
	}
</style>
