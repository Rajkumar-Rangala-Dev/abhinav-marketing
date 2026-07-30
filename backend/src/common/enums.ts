// Central place for the string "enums" (SQLite has no native enum type).
// Keeping them here means the DB layer and the domain logic agree on values.

export const UnitType = {
  KG: 'KG',
  PIECE: 'PIECE',
} as const;
export type UnitType = (typeof UnitType)[keyof typeof UnitType];

export const UserRole = {
  CUSTOMER: 'customer',
  PICKER: 'picker',
  RIDER: 'rider',
  ADMIN: 'admin',
} as const;
export type UserRole = (typeof UserRole)[keyof typeof UserRole];

export const PaymentMethod = {
  UPI: 'upi',
  CARD: 'card',
  COD: 'cod',
  WALLET: 'wallet',
} as const;
export type PaymentMethod = (typeof PaymentMethod)[keyof typeof PaymentMethod];

export const PaymentStatus = {
  PREAUTHORIZED: 'preauthorized',
  CAPTURED: 'captured',
  REFUNDED: 'refunded',
  VOIDED: 'voided',
  FAILED: 'failed',
} as const;
export type PaymentStatus = (typeof PaymentStatus)[keyof typeof PaymentStatus];

export const ReservationStatus = {
  HELD: 'held',
  CONSUMED: 'consumed',
  RELEASED: 'released',
} as const;
export type ReservationStatus =
  (typeof ReservationStatus)[keyof typeof ReservationStatus];

export const OrderItemStatus = {
  PENDING: 'pending',
  PICKED: 'picked',
  SUBSTITUTED: 'substituted',
  OUT_OF_STOCK: 'out_of_stock',
} as const;
export type OrderItemStatus =
  (typeof OrderItemStatus)[keyof typeof OrderItemStatus];

export const DeliveryStatus = {
  PENDING: 'pending',
  ASSIGNED: 'assigned',
  OUT_FOR_DELIVERY: 'out_for_delivery',
  DELIVERED: 'delivered',
} as const;
export type DeliveryStatus =
  (typeof DeliveryStatus)[keyof typeof DeliveryStatus];
