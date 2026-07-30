/**
 * FEFO (First-Expiry-First-Out) allocation — pure function, no I/O, unit-tested.
 * Given batches for one product (each with an available quantity and expiry) and
 * a required quantity, it consumes from the earliest-expiring batch first so the
 * freshest stock stays on the shelf longest and wastage is minimised.
 */

export interface AllocatableBatch {
  batchId: string;
  qtyAvailable: number; // base units
  expiryDate: Date;
}

export interface Allocation {
  batchId: string;
  qty: number; // base units taken from this batch
}

export interface FefoResult {
  fulfilled: boolean;
  allocations: Allocation[];
  shortBy: number; // base units still unsatisfiable (0 when fulfilled)
}

export function allocateFefo(
  batches: AllocatableBatch[],
  requiredQty: number,
): FefoResult {
  if (requiredQty <= 0) {
    return { fulfilled: true, allocations: [], shortBy: 0 };
  }

  // Earliest expiry first; tie-break on more stock available to reduce fragmentation.
  const ordered = [...batches].sort((a, b) => {
    const byExpiry = a.expiryDate.getTime() - b.expiryDate.getTime();
    return byExpiry !== 0 ? byExpiry : b.qtyAvailable - a.qtyAvailable;
  });

  const allocations: Allocation[] = [];
  let remaining = requiredQty;

  for (const batch of ordered) {
    if (remaining <= 0) break;
    if (batch.qtyAvailable <= 0) continue;
    const take = Math.min(batch.qtyAvailable, remaining);
    allocations.push({ batchId: batch.batchId, qty: take });
    remaining -= take;
  }

  return {
    fulfilled: remaining <= 0,
    allocations,
    shortBy: Math.max(0, remaining),
  };
}
