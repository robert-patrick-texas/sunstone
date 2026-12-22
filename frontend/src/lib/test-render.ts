/**
 * A component's words, for tests of what a person reads: the server's
 * rendering, which needs no browser.
 */
import type { Component } from 'svelte';
import { render } from 'svelte/server';

/** Tags whose words run on with the words beside them. */
const INLINE = 'a|b|button|i|small|span|strong';

/**
 * The words a component shows.
 *
 * @param component - The component.
 * @param props - Its props.
 * @returns Its text, a line for each block, cell, and heading. Words with no
 *   space between them in the page have none here.
 */
export function wordsOf<Props extends Record<string, unknown>>(
	component: Component<Props>,
	props: Props
): string[] {
	const { body } = render(component as Component<Record<string, unknown>>, { props });
	return body
		.replace(/<!--.*?-->/gs, '')
		.replace(new RegExp(`</?(${INLINE})( [^>]*)?>`, 'g'), '')
		.split(/<[^>]*>/)
		.map((words) => words.replace(/&lt;/g, '<').replace(/&amp;/g, '&').replace(/\s+/g, ' ').trim())
		.filter(Boolean);
}
