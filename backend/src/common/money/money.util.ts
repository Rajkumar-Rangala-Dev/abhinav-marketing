import { UnitType } from '../enums';

/**
 * All money is in PAISE (integers). All quantities are in BASE UNITS:
 *   KG    -> grams  (price is per 1000 g)
 *   PIECE -> count  (price is per piece)
 *
 * This module is pure (no I/O) and is the single source of truth for how a
 * line total is derived from quantity + price. It is exercised directly by the
 * cart estimate, the checkout pre-auth, and the fulfillment reconciliation, so
 * the customer's estimate and final bill always use identical math.
 */

/** Compute a line total in paise for the given quantity. */
export function computeLineTotal(
  unitType: UnitType,
  pricePerUnit: number,
  qty: number,
): number {
  if (!Number.isInteger(pricePerUnit) || pricePerUnit < 0) {
    throw new Error(`pricePerUnit must be a non-negative integer (paise)`);
  }
  if (!Number.isInteger(qty) || qty < 0) {
    throw new Error(`qty must be a non-negative integer (base units)`);
  }
  if (unitType === UnitType.KG) {
    // price is per kg (1000 g); round to the nearest paise.
    return Math.round((pricePerUnit * qty) / 1000);
  }
  // PIECE: price is per unit.
  return pricePerUnit * qty;
}

/**
 * Pre-authorization amount for variable-weight orders: the estimate plus a
 * buffer so the actual (possibly heavier) packed weight can be captured without
 * a second authorization. See docs/01 "variable weight & final billing".
 */
export function computePreauthAmount(
  estimatedTotal: number,
  bufferPct: number,
): number {
  if (bufferPct < 0) throw new Error('bufferPct must be >= 0');
  return Math.ceil(estimatedTotal * (1 + bufferPct));
}

/** Human-readable rupees for logs/receipts. Never used for calculations. */
export function paiseToRupees(paise: number): string {
  const sign = paise < 0 ? '-' : '';
  const abs = Math.abs(paise);
  return `${sign}₹${(abs / 100).toFixed(2)}`;
}
