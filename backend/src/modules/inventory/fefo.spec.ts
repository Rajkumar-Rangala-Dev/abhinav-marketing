import { allocateFefo, AllocatableBatch } from './fefo';

const d = (iso: string) => new Date(iso);

describe('allocateFefo', () => {
  it('consumes the earliest-expiring batch first', () => {
    const batches: AllocatableBatch[] = [
      { batchId: 'fresh', qtyAvailable: 5000, expiryDate: d('2026-08-10') },
      { batchId: 'old', qtyAvailable: 5000, expiryDate: d('2026-08-02') },
    ];
    const res = allocateFefo(batches, 3000);
    expect(res.fulfilled).toBe(true);
    expect(res.allocations).toEqual([{ batchId: 'old', qty: 3000 }]);
  });

  it('spans multiple batches in expiry order when one is not enough', () => {
    const batches: AllocatableBatch[] = [
      { batchId: 'old', qtyAvailable: 2000, expiryDate: d('2026-08-02') },
      { batchId: 'mid', qtyAvailable: 2000, expiryDate: d('2026-08-05') },
      { batchId: 'fresh', qtyAvailable: 2000, expiryDate: d('2026-08-09') },
    ];
    const res = allocateFefo(batches, 5000);
    expect(res.fulfilled).toBe(true);
    expect(res.allocations).toEqual([
      { batchId: 'old', qty: 2000 },
      { batchId: 'mid', qty: 2000 },
      { batchId: 'fresh', qty: 1000 },
    ]);
  });

  it('reports a shortfall when total stock is insufficient', () => {
    const batches: AllocatableBatch[] = [
      { batchId: 'a', qtyAvailable: 1000, expiryDate: d('2026-08-02') },
    ];
    const res = allocateFefo(batches, 2500);
    expect(res.fulfilled).toBe(false);
    expect(res.shortBy).toBe(1500);
  });

  it('skips depleted batches', () => {
    const batches: AllocatableBatch[] = [
      { batchId: 'empty', qtyAvailable: 0, expiryDate: d('2026-08-01') },
      { batchId: 'stocked', qtyAvailable: 1000, expiryDate: d('2026-08-05') },
    ];
    const res = allocateFefo(batches, 500);
    expect(res.allocations).toEqual([{ batchId: 'stocked', qty: 500 }]);
  });

  it('returns nothing for a zero requirement', () => {
    const res = allocateFefo([], 0);
    expect(res).toEqual({ fulfilled: true, allocations: [], shortBy: 0 });
  });
});
