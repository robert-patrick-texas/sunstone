import { afterEach, expect, it } from 'vitest';
import { ui } from '../state.svelte.ts';
import { layeredIndex } from '../test-fixture.ts';
import { wordsOf } from '../test-render.ts';
import LogicalView from './LogicalView.svelte';

afterEach(() => {
	ui.networks = [];
});

it('says "1 site" of a network at one', () => {
	const props = { index: layeredIndex(), path: null, impact: null, live: null, status: null };
	ui.networks = ['red'];
	expect(wordsOf(LogicalView, props).find((l) => l.startsWith('red'))).toMatch(/ · 1 site$/);
	ui.networks = ['blue'];
	expect(wordsOf(LogicalView, props).find((l) => l.startsWith('blue'))).toMatch(/ · 2 sites$/);
});
