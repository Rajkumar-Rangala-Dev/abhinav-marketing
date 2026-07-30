/**
 * Geospatial helpers. In production these run in PostGIS (ST_Contains,
 * ST_DWithin). Here we implement them in application code so the platform runs
 * with zero geo infrastructure. The interfaces are DB-agnostic, so moving the
 * serviceability check into PostGIS later does not change callers.
 */

export interface LatLng {
  lat: number;
  lng: number;
}

/** A polygon ring as [lng, lat] pairs (GeoJSON order). */
export type PolygonRing = [number, number][];

/**
 * Point-in-polygon via ray casting. Returns true if the point is inside the
 * ring. Coordinates are treated as planar, which is accurate at city scale.
 */
export function isPointInPolygon(point: LatLng, ring: PolygonRing): boolean {
  const { lat, lng } = point;
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i]; // [lng, lat]
    const [xj, yj] = ring[j];
    const intersect =
      yi > lat !== yj > lat &&
      lng < ((xj - xi) * (lat - yi)) / (yj - yi) + xi;
    if (intersect) inside = !inside;
  }
  return inside;
}

const EARTH_RADIUS_KM = 6371;

/** Great-circle distance in kilometres between two points. */
export function haversineKm(a: LatLng, b: LatLng): number {
  const toRad = (d: number) => (d * Math.PI) / 180;
  const dLat = toRad(b.lat - a.lat);
  const dLng = toRad(b.lng - a.lng);
  const lat1 = toRad(a.lat);
  const lat2 = toRad(b.lat);
  const h =
    Math.sin(dLat / 2) ** 2 +
    Math.sin(dLng / 2) ** 2 * Math.cos(lat1) * Math.cos(lat2);
  return 2 * EARTH_RADIUS_KM * Math.asin(Math.sqrt(h));
}
