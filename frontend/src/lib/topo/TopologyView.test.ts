import { afterEach, expect, it } from 'vitest';
import { shortestPaths } from '../paths.ts';
import { topo } from '../state.svelte.ts';
import { layeredIndex } from '../test-fixture.ts';
import { wordsOf } from '../test-render.ts';
import TopologyView from './TopologyView.svelte';

const scope = topo.scope;
afterEach(() => {
	topo.scope = scope;
});

it('says "1 hop" of a path of one link', () => {
	const index = layeredIndex();
	const path = shortestPaths(index, 'c-wan-01', 'c-acc-01');
	topo.scope = 'path';
	expect(
		wordsOf(TopologyView, { index, path, impact: null, live: null, discovery: null })
	).toContain('c-wan-01 → c-acc-01 · 1 hop · 1 path · 2 devices');
});
