import { Injectable } from '@nestjs/common';
import { PrismaService } from '../../common/prisma/prisma.service';
import {
  haversineKm,
  isPointInPolygon,
  LatLng,
  PolygonRing,
} from '../../common/geo/geo.util';

export interface ServiceabilityResult {
  serviceable: boolean;
  zone?: { id: string; name: string; city: string };
  nearestDarkStore?: {
    id: string;
    name: string;
    distanceKm: number;
  };
}

/**
 * Decides whether a customer location is inside a serviceable zone (the ~20 km
 * Vizag polygon) and picks the nearest active dark store. Stock-aware store
 * selection happens at checkout (Inventory); this is the geo gate the app hits
 * on address entry.
 */
@Injectable()
export class ServiceabilityService {
  constructor(private readonly prisma: PrismaService) {}

  /** List active zones (for the app to discover coverage). */
  async listZones() {
    const zones = await this.prisma.zone.findMany({
      where: { status: 'active' },
      include: { darkStores: { where: { status: 'active' } } },
    });
    return zones.map((z) => ({
      id: z.id,
      name: z.name,
      city: z.city,
      darkStores: z.darkStores.map((d) => ({
        id: d.id,
        name: d.name,
        lat: d.lat,
        lng: d.lng,
      })),
    }));
  }

  async check(point: LatLng): Promise<ServiceabilityResult> {
    const zones = await this.prisma.zone.findMany({
      where: { status: 'active' },
      include: { darkStores: { where: { status: 'active' } } },
    });

    for (const zone of zones) {
      const ring = JSON.parse(zone.polygon) as PolygonRing;
      if (!isPointInPolygon(point, ring)) continue;

      // Nearest active dark store in this zone (by great-circle distance).
      let nearest:
        | { id: string; name: string; distanceKm: number }
        | undefined;
      for (const ds of zone.darkStores) {
        const distanceKm = haversineKm(point, { lat: ds.lat, lng: ds.lng });
        if (!nearest || distanceKm < nearest.distanceKm) {
          nearest = { id: ds.id, name: ds.name, distanceKm };
        }
      }

      return {
        serviceable: true,
        zone: { id: zone.id, name: zone.name, city: zone.city },
        nearestDarkStore: nearest,
      };
    }

    return { serviceable: false };
  }
}
