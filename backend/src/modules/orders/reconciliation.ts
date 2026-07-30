import { UnitType } from '../../common/enums';
import { computeLineTotal } from '../../common/money/money.util';

/**
 * Variable-weight reconciliation (see docs/01). After the picker weighs each
 * item, the final bill is recomputed from the ACTUAL packed quantity using the
 * exact same line-total math the estimate used — guaranteeing the customer's
 * estimate and final bill are consistent. Pure and unit-tested.
 */

export interface ReconcilableItem {
  productId: string;
  unitType: UnitType;
  unitPrice: number; // paise per selling unit (snapshot at order time)
  requestedQty: number; // base units
  packedQty: number; // actual packed base units
}

export interface ItemReconciliation {
  productId: string;
  packedQty: number;
  finalLineTotal: number;
}

export interface ReconciliationResult {
  items: ItemReconciliation[];
  finalItemsTotal: number;
  finalTotal: number; // items + deliveryFee - discount
  delta: number; // finalTotal - estimatedTotal (negative => refund due)
}

export function reconcile(
  items: ReconcilableItem[],
  deliveryFee: number,
  discount: number,
  estimatedTotal: number,
): ReconciliationResult {
  const reconciledItems: ItemReconciliation[] = items.map((i) => ({
    productId: i.productId,
    packedQty: i.packedQty,
    finalLineTotal: computeLineTotal(i.unitType, i.unitPrice, i.packedQty),
  }));

  const finalItemsTotal = reconciledItems.reduce(
    (sum, i) => sum + i.finalLineTotal,
    0,
  );
  const finalTotal = finalItemsTotal + deliveryFee - discount;

  return {
    items: reconciledItems,
    finalItemsTotal,
    finalTotal,
    delta: finalTotal - estimatedTotal,
  };
}
