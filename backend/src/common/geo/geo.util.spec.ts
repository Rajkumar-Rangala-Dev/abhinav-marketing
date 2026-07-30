import { haversineKm, isPointInPolygon, PolygonRing } from './geo.util';

// The same Visakhapatnam polygon used by the seed ([lng, lat] pairs).
const VIZAG: PolygonRing = [
  [83.03, 17.86],
  [83.41, 17.86],
  [83.45, 17.68],
  [83.41, 17.51],
  [83.03, 17.51],
  [82.99, 17.68],
  [83.03, 17.86],
];

describe('geo.util', () => {
  describe('isPointInPolygon (serviceability geofence)', () => {
    it('accepts the Vizag city centre', () => {
      expect(isPointInPolygon({ lat: 17.6868, lng: 83.2185 }, VIZAG)).toBe(true);
    });

    it('accepts the MVP Colony demo address', () => {
      expect(isPointInPolygon({ lat: 17.74, lng: 83.335 }, VIZAG)).toBe(true);
    });

    it('rejects Vijayawada (well outside the 20 km zone)', () => {
      expect(isPointInPolygon({ lat: 16.5, lng: 80.6 }, VIZAG)).toBe(false);
    });

    it('rejects a point just outside the northern edge', () => {
      expect(isPointInPolygon({ lat: 18.2, lng: 83.2 }, VIZAG)).toBe(false);
    });
  });

  describe('haversineKm (dark-store proximity)', () => {
    it('is ~0 for the same point', () => {
      expect(haversineKm({ lat: 17.71, lng: 83.305 }, { lat: 17.71, lng: 83.305 })).toBeCloseTo(0, 5);
    });

    it('measures a realistic intra-city distance', () => {
      // Siripuram DS -> MVP Colony address is a few km.
      const km = haversineKm({ lat: 17.71, lng: 83.305 }, { lat: 17.74, lng: 83.335 });
      expect(km).toBeGreaterThan(2);
      expect(km).toBeLessThan(8);
    });
  });
});
