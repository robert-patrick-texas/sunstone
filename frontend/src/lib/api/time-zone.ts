/**
 * The master zone, from `GET /api/time-zone`: every time is shown in it.
 */
import type { components } from './schema.d.ts';

export type TimeZoneInfo = components['schemas']['TimeZoneInfo'];

/**
 * Fetch the master zone.
 *
 * @returns An IANA name, such as `America/New_York`.
 * @throws Error when the API answers with anything but 200.
 */
export async function fetchTimeZone(): Promise<string> {
	const response = await fetch('api/time-zone');
	if (!response.ok) throw new Error(`GET /api/time-zone answered ${response.status}`);
	return ((await response.json()) as TimeZoneInfo).time_zone;
}
