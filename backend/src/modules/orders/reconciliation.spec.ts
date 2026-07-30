import { UnitType } from '../../common/enums';
import { reconcile, ReconcilableItem } from './reconciliation';

describe('reconcile (variable-weight final billing)', () => {
  it('bills to the ACTUAL packed weight, computing a refund when lighter', () => {
    // Ordered 1 kg tomato @ ₹40 (estimate ₹40) but only 970 g was packed.
    const items: ReconcilableItem[] = [
      {
        productId: 'tomato',
        unitType: UnitType.KG,
        unitPrice: 4000,
        requestedQty: 1000,
        packedQty: 970,
      },
    ];
    const deliveryFee = 2900;
    const estimatedTotal = 4000 + deliveryFee; // ₹69.00

    const res = reconcile(items, deliveryFee, 0, estimatedTotal);

    expect(res.items[0].finalLineTotal).toBe(3880); // ₹38.80
    expect(res.finalItemsTotal).toBe(3880);
    expect(res.finalTotal).toBe(3880 + deliveryFee); // ₹67.80
    expect(res.delta).toBe(-120); // ₹1.20 refund due
  });

  it('charges more (positive delta) when the packed weight is heavier', () => {
    const items: ReconcilableItem[] = [
      {
        productId: 'onion',
        unitType: UnitType.KG,
        unitPrice: 3500,
        requestedQty: 1000,
        packedQty: 1050,
      },
    ];
    const res = reconcile(items, 0, 0, 3500);
    expect(res.finalTotal).toBe(3675);
    expect(res.delta).toBe(175);
  });

  it('handles mixed KG + PIECE baskets and a discount', () => {
    const items: ReconcilableItem[] = [
      { productId: 'potato', unitType: UnitType.KG, unitPrice: 3000, requestedQty: 2000, packedQty: 1980 },
      { productId: 'coconut', unitType: UnitType.PIECE, unitPrice: 3500, requestedQty: 2, packedQty: 2 },
    ];
    // potato: 3000*1980/1000 = 5940 ; coconut: 7000 ; items = 12940
    const res = reconcile(items, 2900, 1000, 20000);
    expect(res.finalItemsTotal).toBe(12940);
    expect(res.finalTotal).toBe(12940 + 2900 - 1000); // 14840
    expect(res.delta).toBe(14840 - 20000); // -5160
  });
});
