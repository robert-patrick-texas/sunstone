<!--
@component
What discovery says about a device or links: for a device, whether it
answered the latest run, how many of its documented links devices confirm,
and the findings that involve it; for links, each one's check, with the
finding about it if there is one. A finding of the latest run that offers
a fix can be reviewed from here, or marked expected, and a link fixed in
Sunstone, or expected not to be seen, says so. One about a neighbor not in
the topology offers overrides, made here, and one repeated on the same port
of many devices with one role, a rule. For a site, the findings on its devices.
Folded, it is one line, with how many findings there are, and it starts open
while the Discovery list shows.
-->
<script lang="ts">
	import type { Change } from './api/changes.ts';
	import type { Comparison, Finding } from './api/discovery.ts';
	import type { OverrideKind } from './api/overrides.ts';
	import {
		changeOf,
		CHECK_DETAIL,
		CHECK_LABEL,
		deviceCheck,
		EXPECTABLE,
		expectationOf,
		findingTarget,
		linkCheck,
		NO_FIX,
		overrideOffers,
		seenWhen
	} from './discovery.ts';
	import OverrideForm from './OverrideForm.svelte';
	import { named, ruleOffers, type RuleOffer } from './overrides.svelte.ts';
	import Part from './Part.svelte';
	import RuleForm from './RuleForm.svelte';
	import { reviewFix, ui, type Selection } from './state.svelte.ts';
	import { clock } from './time.svelte.ts';
	import { linkName, plural, type TopologyIndex } from './topology.ts';

	const {
		index,
		comparison,
		changes,
		item,
		folded = false
	}: {
		index: TopologyIndex;
		comparison: Comparison | null;
		/** Fixes accepted into the documentation, and findings marked expected, newest first. */
		changes: Change[];
		item: Selection;
		/** Whether it is one line that opens. */
		folded?: boolean;
	} = $props();

	/** Links listed one by one; a bundle of many says how many more. */
	const MAX_LINKS = 4;

	/** The findings that involve what is selected. */
	const found = $derived.by(() => {
		if (!comparison) return [];
		if (item.kind === 'device') return deviceCheck(comparison, index, item.id).findings;
		if (item.kind === 'links') {
			return comparison.findings.filter((f) => f.link && item.ids.includes(f.link));
		}
		const here = new Set((index.devicesBySite.get(item.id) ?? []).map((d) => d.name));
		return comparison.findings.filter((f) => f.devices.some((d) => here.has(d)));
	});
	const title = $derived.by(() => {
		if (!folded) return 'Discovery';
		if (found.length || !comparison || item.kind !== 'links') return `Discovery (${found.length})`;
		const [only] = item.ids;
		return item.ids.length === 1 && only
			? `Discovery: ${CHECK_LABEL[linkCheck(comparison, only)]?.toLowerCase()}`
			: `Discovery: ${plural(item.ids.length, 'link')} checked`;
	});

	/** The override a finding offers being made, if any. */
	let offering = $state<{ finding: string; kind: OverrideKind } | null>(null);

	/** The overrides a finding offers, from the latest run only. */
	const offersOf = (f: Finding) => (ui.at === null ? overrideOffers(f, index) : []);

	/** The rules repeated findings offer, from the latest run only. */
	const rules = $derived(
		ui.at === null && comparison ? ruleOffers(comparison.findings, index) : []
	);
	/** The rule a finding offers being made, if any, by its key. */
	let ruling = $state<{ offer: string; finding: string } | null>(null);

	/** An offer of a rule, as the form open on it knows it. */
	const keyOf = (r: RuleOffer) => `${r.label} ${r.findings[0]}`;
</script>

{#snippet fixOf(f: Finding)}
	{#if ui.at === null && f.fix}
		<br /><button class="link" onclick={() => reviewFix(f.id, findingTarget(f))}>
			Fix: {named(f.fix.summary)}
		</button>
	{:else if NO_FIX[f.kind]}
		<br /><span class="muted">{NO_FIX[f.kind]}</span>
	{/if}
	{#if ui.at === null && EXPECTABLE.has(f.kind)}
		<br /><button class="link" onclick={() => reviewFix(f.id, findingTarget(f), true)}>
			Mark expected…
		</button>
	{/if}
	{#each offersOf(f) as o (o.kind)}
		<br /><button
			class="link"
			aria-pressed={offering?.finding === f.id && offering.kind === o.kind}
			onclick={() => {
				ruling = null;
				offering = { finding: f.id, kind: o.kind };
			}}
		>
			{o.label}
		</button>
	{/each}
	{#each rules.filter((r) => r.findings.includes(f.id)) as r (keyOf(r))}
		<br /><button
			class="link"
			aria-pressed={ruling?.finding === f.id && ruling.offer === keyOf(r)}
			onclick={() => {
				offering = null;
				ruling = { offer: keyOf(r), finding: f.id };
			}}
		>
			{r.label}
		</button>
	{/each}
{/snippet}

{#snippet overrideOf(f: Finding)}
	{const making = $derived(
		offersOf(f).find((o) => offering?.finding === f.id && offering.kind === o.kind)
	)}
	{const ruled = $derived(
		ruling?.finding === f.id ? rules.find((r) => keyOf(r) === ruling?.offer) : undefined
	)}
	{#if making}
		<!-- Made afresh for each offer, from its preset. -->
		{#key making.kind}
			<div class="override">
				<OverrideForm
					of={making.of}
					{index}
					kinds={[making.kind]}
					preset={{ kind: making.kind, value: making.value }}
					onmade={() => (offering = null)}
					oncancel={() => (offering = null)}
				/>
			</div>
		{/key}
	{/if}
	{#if ruled}
		<!-- Made afresh for each offer, from its draft. -->
		{#key keyOf(ruled)}
			<div class="override">
				<RuleForm
					{index}
					preset={ruled.draft}
					onmade={() => (ruling = null)}
					oncancel={() => (ruling = null)}
				/>
			</div>
		{/key}
	{/if}
{/snippet}

{#snippet expectedBy(change: Change | undefined)}
	{#if change}
		<span class="muted">· {change.by} at {clock(change.at)}: {change.note}</span>
	{/if}
{/snippet}

{#snippet findingOf(f: Finding, historyFrom: string | null | undefined)}
	{const when = $derived(seenWhen(f, historyFrom))}
	<p class="finding">
		<b>{named(f.title)}</b><br /><span class="muted">
			{named(f.detail)}{when ? ` · seen ${when}` : ''}
		</span>
		{@render fixOf(f)}
	</p>
	{@render overrideOf(f)}
{/snippet}

{#if comparison && (item.kind !== 'site' || found.length)}
	<Part {title} {folded} open={ui.problemsOpen && ui.sideTab === 'discovery'}>
		{#if item.kind === 'site'}
			{#each found as f (f.id)}{@render findingOf(f, comparison.history_from)}{/each}
		{:else if item.kind === 'device'}
			{const check = $derived(deviceCheck(comparison, index, item.id))}
			{#if check.polled}
				<p>
					{check.confirmed} of {plural(check.links, 'documented link')} confirmed
					<span class="muted">· at {clock(comparison.at)}</span>
				</p>
				{#if check.endpoints}
					<p class="muted">
						{check.endpoints} endpoint{check.endpoints === 1 ? '' : 's'} (phones, hosts) on ports no link
						documents: access, not findings
					</p>
				{/if}
			{:else}
				<p class="muted">
					It did not answer the latest run (not polled, or down), so only its neighbors can confirm
					its links.
				</p>
			{/if}
			{#each check.findings as f (f.id)}{@render findingOf(f, comparison.history_from)}{/each}
			{#each comparison.expected.filter((f) => f.devices.includes(item.id)) as f (f.id)}
				<p class="fixed">
					Expected: {named(f.title)}
					{@render expectedBy(changes.find((c) => c.fix.kind === 'expect' && c.finding === f.id))}
				</p>
			{/each}
		{:else}
			{#each item.ids.slice(0, MAX_LINKS) as id (id)}
				{const link = $derived(index.links.get(id))}
				{const check = $derived(linkCheck(comparison, id))}
				{const finding = $derived(comparison.findings.find((f) => f.link === id))}
				{const fixed = $derived(changeOf(changes, id))}
				{#if link}
					<p class={{ finding: !['confirmed', 'provider', 'nothing'].includes(check) }}>
						{#if item.ids.length > 1}{named(linkName(link))}:{' '}{/if}<b>
							{finding?.kind === 'boundary' ? 'Our own device across it' : CHECK_LABEL[check]}
						</b>
						<span class="muted">
							{#if finding}· {named(finding.detail)}
							{:else if check === 'confirmed' || check === 'provider'}· {CHECK_DETAIL[check] ??
									'seen'} at {clock(comparison.at)}
							{:else if CHECK_DETAIL[check]}· {CHECK_DETAIL[check]}
							{/if}
						</span>
						{#if finding}{@render fixOf(finding)}{/if}
					</p>
					{#if finding}{@render overrideOf(finding)}{/if}
					{const expectation = $derived(
						check === 'expected' && link ? expectationOf(comparison, changes, link) : null
					)}
					{#if expectation}
						<p class="fixed">
							Expected: {named(expectation.change?.title ?? expectation.finding.title)}
							{@render expectedBy(expectation.change)}
						</p>
					{/if}
					{#if fixed}
						<p class="fixed">
							Fixed here by {fixed.by} at {clock(fixed.at)}{fixed.note ? `: ${fixed.note}` : ''}
							<span class="muted">· not yet in the source of truth</span>
						</p>
					{/if}
				{/if}
			{/each}
			{#if item.ids.length > MAX_LINKS}
				<p class="muted">and {plural(item.ids.length - MAX_LINKS, 'more link')}</p>
			{/if}
		{/if}
	</Part>
{/if}

<style>
	p {
		margin: 4px 0;
	}
	.finding {
		padding-left: 8px;
		border-left: 3px solid var(--edge-attention);
	}
	.muted {
		color: var(--ink-muted);
	}
	.fixed {
		padding-left: 8px;
		border-left: 3px solid var(--series-4);
	}
	.override {
		margin: 0 0 8px;
		padding-left: 8px;
		border-left: 3px solid var(--edge-attention);
	}
</style>
