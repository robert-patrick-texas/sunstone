import { expect, it } from 'vitest';
import { render } from 'svelte/server';
import NetworkMenu from './NetworkMenu.svelte';
import { layeredIndex, standing } from './test-fixture.ts';

it('says that its badge counts the named networks, and not the whole', () => {
	const status = {
		at: '2026-11-07T15:00:00Z',
		whole: standing(null, { status: 'degraded' }),
		networks: [
			standing('black', { status: 'degraded' }),
			standing('blue', { caveats: ['black degraded at C'] }),
			standing('grey', { status: 'offline' })
		],
		resources: []
	};
	const { body } = render(NetworkMenu, { props: { index: layeredIndex(), status } });
	const badge = /<span [^>]*title="([^"]*)"[^>]*>\s*(\d+)/.exec(body);
	expect(badge?.slice(1)).toEqual([
		'Named networks not operational (the whole network is not counted)',
		'2'
	]);
});
