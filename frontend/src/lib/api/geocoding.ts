/**
 * Finding a site's position online (`/api/geocoding`): which services are
 * on, and what one finds for an address. The server asks the service, never
 * the browser.
 *
 * The types are aliases of `schema.d.ts`, generated from the backend's
 * OpenAPI description.
 */
import { send } from './http.ts';
import type { components } from './schema.d.ts';

type Schemas = components['schemas'];
export type GeocodingServices = Schemas['GeocodingServices'];
export type Address = Schemas['Address'];
export type Geocoded = Schemas['Geocoded'];
export type GeocodeMatch = Schemas['GeocodeMatch'];

/**
 * Which services find positions online, as the server's settings say.
 *
 * @returns Whether the US Census Bureau's geocoder and a Nominatim server are on.
 * @throws Error when the API refuses.
 */
export function fetchServices(): Promise<GeocodingServices> {
	return send('GET', 'api/geocoding');
}

/**
 * Find positions for an address. The server picks the service: the Census
 * Bureau's for a US address when it is on, else Nominatim.
 *
 * @param address - The address fields; null for a field not given.
 * @returns The service asked, its matches, best first, and the credit it asks for.
 * @throws Error with the API's reason: no service is on for the address, or
 *   the service failed or did not answer in time.
 */
export function findPosition(address: Address): Promise<Geocoded> {
	return send('POST', 'api/geocoding', address);
}
