"use client";

import { Banknote, CreditCard, MapPin, Plus, Truck } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/form";
import { browserFetch } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/client";
import type {
  AddressPublic,
  DeliveryOptionsPublic,
  DeliverySlotPublic,
  PlaceOrderResponse,
  QuotePublic,
  User,
} from "@/lib/api/types";
import { useCart } from "@/lib/cart/cart-context";
import { openRazorpayCheckout } from "@/lib/payments/razorpay";
import { cn, formatDistance, formatPaise, formatUnit } from "@/lib/utils";

import { AddressForm } from "./address-form";

type PaymentChoice = "razorpay" | "cod";

export interface CheckoutFlowProps {
  initialCart: QuotePublic;
  addresses: AddressPublic[];
  delivery: DeliveryOptionsPublic;
  user: User;
  razorpayKeyConfigured: boolean;
  /**
   * Whether the shop offers online payment at all.
   *
   * Distinct from `quote.online_payment_available`, which can be false for a
   * single order. When the shop simply does not take card and UPI yet, the
   * option is left out rather than shown greyed out: a permanently disabled
   * "unavailable right now" reads as a fault and generates support calls.
   */
  onlinePaymentOffered: boolean;
}

export function CheckoutFlow({
  initialCart,
  addresses: initialAddresses,
  delivery,
  user,
  razorpayKeyConfigured,
  onlinePaymentOffered,
}: CheckoutFlowProps) {
  const router = useRouter();
  const cart = useCart();

  const [addresses, setAddresses] = useState(initialAddresses);
  const [addingAddress, setAddingAddress] = useState(initialAddresses.length === 0);
  const [addressId, setAddressId] = useState<number | null>(
    () => pickDefaultAddress(initialAddresses),
  );

  const availableSlots = delivery.slots.filter((slot) => slot.is_available);
  const [slotValue, setSlotValue] = useState<string>(availableSlots[0]?.value ?? "");
  const [payment, setPayment] = useState<PaymentChoice>("cod");
  const [note, setNote] = useState("");

  const [quote, setQuote] = useState<QuotePublic>(initialCart);
  const [quoting, setQuoting] = useState(false);
  const [placing, setPlacing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [paymentNotice, setPaymentNotice] = useState<string | null>(null);

  // Re-quote whenever the address changes: the delivery fee depends on distance.
  const refreshQuote = useCallback(
    async (selectedAddressId: number | null) => {
      setQuoting(true);
      setError(null);
      try {
        const next = await browserFetch<QuotePublic>("/cart/quote", {
          method: "POST",
          body: { address_id: selectedAddressId },
        });
        setQuote(next);
      } catch (cause) {
        setError(
          cause instanceof ApiError ? cause.message : "We could not price your order.",
        );
      } finally {
        setQuoting(false);
      }
    },
    [],
  );

  useEffect(() => {
    void refreshQuote(addressId);
  }, [addressId, refreshQuote]);

  // Fall back to cash if online payment is unavailable, and vice versa.
  useEffect(() => {
    const methods = quote.available_payment_methods ?? [];
    if (methods.length === 0) return;
    if (!methods.includes(payment)) setPayment(methods[0] as PaymentChoice);
  }, [quote.available_payment_methods, payment]);

  const selectedAddress = addresses.find((address) => address.id === addressId) ?? null;
  const onlineAvailable = quote.online_payment_available && razorpayKeyConfigured;

  const blockingReason = firstBlockingReason(quote, slotValue);

  async function placeOrder() {
    if (!addressId || !slotValue) return;

    setPlacing(true);
    setError(null);
    setPaymentNotice(null);

    try {
      const result = await browserFetch<PlaceOrderResponse>("/orders", {
        method: "POST",
        body: {
          address_id: addressId,
          delivery_slot: slotValue,
          payment_method: payment,
          customer_note: note.trim() || null,
        },
      });

      // The server cart is now empty; keep the browser copy in step so the header
      // badge does not keep showing stale items.
      cart.clear();

      if (!result.requires_payment || !result.payment) {
        router.push(`/orders/${result.order.order_number}?placed=1`);
        return;
      }

      const outcome = await openRazorpayCheckout(result.payment);

      if (outcome.outcome === "paid") {
        await browserFetch("/payments/razorpay/verify", {
          method: "POST",
          body: {
            razorpay_order_id: outcome.razorpay_order_id,
            razorpay_payment_id: outcome.razorpay_payment_id,
            razorpay_signature: outcome.razorpay_signature,
          },
        });
        router.push(`/orders/${result.order.order_number}?paid=1`);
        return;
      }

      // Dismissed or failed: the order exists and is awaiting payment, so send
      // them to it rather than losing the order entirely.
      setPaymentNotice(
        outcome.outcome === "dismissed"
          ? "Payment was cancelled. Your order is saved and you can pay from the order page."
          : outcome.description,
      );
      router.push(`/orders/${result.order.order_number}?payment=incomplete`);
    } catch (cause) {
      setError(
        cause instanceof ApiError
          ? cause.message
          : "We could not place your order. Please try again.",
      );
    } finally {
      setPlacing(false);
    }
  }

  return (
    <div className="grid gap-8 lg:grid-cols-[1fr_380px]">
      <div className="space-y-6">
        {error && <Alert tone="error">{error}</Alert>}
        {paymentNotice && <Alert tone="warning">{paymentNotice}</Alert>}

        {/* --- Address ------------------------------------------------- */}
        <section className="rounded-xl border border-gray-200 bg-white p-5">
          <div className="flex items-center justify-between gap-3">
            <h2 className="flex items-center gap-2 text-base font-semibold text-gray-900">
              <MapPin className="h-4 w-4 text-brand-600" aria-hidden="true" />
              Delivery address
            </h2>
            {!addingAddress && addresses.length > 0 && (
              <Button variant="ghost" size="sm" onClick={() => setAddingAddress(true)}>
                <Plus className="h-4 w-4" aria-hidden="true" />
                Add new
              </Button>
            )}
          </div>

          {addingAddress ? (
            <div className="mt-4">
              <AddressForm
                defaultName={user.name}
                defaultPhone={user.phone ?? undefined}
                onCancel={addresses.length > 0 ? () => setAddingAddress(false) : undefined}
                onSaved={(saved) => {
                  setAddresses((current) => [
                    saved,
                    ...current.map((item) => ({ ...item, is_default: false })),
                  ]);
                  setAddressId(saved.id);
                  setAddingAddress(false);
                }}
              />
            </div>
          ) : (
            <ul className="mt-4 space-y-3">
              {addresses.map((address) => (
                <li key={address.id}>
                  <label
                    className={cn(
                      "flex cursor-pointer gap-3 rounded-lg border p-3 transition-colors",
                      address.id === addressId
                        ? "border-brand-600 bg-brand-50 ring-1 ring-brand-600"
                        : "border-gray-300 hover:border-gray-400",
                      !address.is_serviceable && "opacity-70",
                    )}
                  >
                    <input
                      type="radio"
                      name="address"
                      className="mt-1 h-4 w-4 border-gray-300 text-brand-600 focus:ring-brand-500"
                      checked={address.id === addressId}
                      onChange={() => setAddressId(address.id)}
                    />
                    <span className="min-w-0 flex-1 text-sm">
                      <span className="flex flex-wrap items-center gap-2">
                        <span className="font-medium text-gray-900">{address.label}</span>
                        {address.is_default && <Badge tone="neutral">Default</Badge>}
                        {address.is_serviceable ? (
                          typeof address.distance_km === "number" && (
                            <Badge tone="success">
                              {formatDistance(address.distance_km)}
                            </Badge>
                          )
                        ) : (
                          <Badge tone="danger">Outside our area</Badge>
                        )}
                      </span>
                      <span className="mt-1 block text-gray-600">
                        {[
                          address.line1,
                          address.line2,
                          address.landmark,
                          address.area,
                          address.city,
                          address.pincode,
                        ]
                          .filter(Boolean)
                          .join(", ")}
                      </span>
                      <span className="mt-0.5 block text-xs text-gray-500">
                        {address.contact_name} &middot; {address.contact_phone}
                      </span>
                      {!address.is_serviceable && address.serviceability_note && (
                        <span className="mt-1 block text-xs text-red-600">
                          {address.serviceability_note}
                        </span>
                      )}
                    </span>
                  </label>
                </li>
              ))}
            </ul>
          )}
        </section>

        {/* --- Slot --------------------------------------------------- */}
        <section className="rounded-xl border border-gray-200 bg-white p-5">
          <h2 className="flex items-center gap-2 text-base font-semibold text-gray-900">
            <Truck className="h-4 w-4 text-brand-600" aria-hidden="true" />
            When should we deliver?
          </h2>
          <p className="mt-1 text-sm text-gray-600">{delivery.note}</p>

          {availableSlots.length === 0 ? (
            <Alert tone="warning" className="mt-4">
              No delivery slots are open at the moment. Please try again later or call the store.
            </Alert>
          ) : (
            <SlotPicker slots={availableSlots} value={slotValue} onChange={setSlotValue} />
          )}
        </section>

        {/* --- Payment ------------------------------------------------ */}
        <section className="rounded-xl border border-gray-200 bg-white p-5">
          <h2 className="text-base font-semibold text-gray-900">How would you like to pay?</h2>

          <div className="mt-4 space-y-3">
            {onlinePaymentOffered && (
              <PaymentOption
                icon={CreditCard}
                title="Pay online"
                description="UPI, cards or netbanking through Razorpay. Secure and instant."
                value="razorpay"
                checked={payment === "razorpay"}
                disabled={!onlineAvailable}
                disabledReason="Online payment is unavailable for this order."
                onSelect={() => setPayment("razorpay")}
              />
            )}
            <PaymentOption
              icon={Banknote}
              title="Cash on delivery"
              description="Pay our delivery person when your order arrives."
              value="cod"
              checked={payment === "cod"}
              disabled={!quote.cod_available}
              disabledReason="Cash on delivery is not available for this order."
              onSelect={() => setPayment("cod")}
            />
          </div>

          <div className="mt-4">
            <Textarea
              label="Anything we should know? (optional)"
              name="customer_note"
              value={note}
              onChange={(event) => setNote(event.target.value.slice(0, 500))}
              placeholder="Ring the bell twice, leave with the security guard, etc."
              rows={2}
            />
          </div>
        </section>
      </div>

      {/* --- Summary ------------------------------------------------- */}
      <aside className="lg:sticky lg:top-28 lg:self-start">
        <div className="rounded-xl border border-gray-200 bg-white p-5 shadow-card">
          <h2 className="text-base font-semibold text-gray-900">Your order</h2>

          <ul className="mt-3 space-y-2 text-sm">
            {quote.lines.map((line) => (
              <li key={line.variant_id} className="flex justify-between gap-3">
                <span className="min-w-0 text-gray-700">
                  <span className="line-clamp-1">{line.product_name}</span>
                  <span className="text-xs text-gray-500">
                    {line.variant_label} &middot; {formatUnit(line.unit, line.unit_value)} &times;{" "}
                    {line.qty}
                  </span>
                </span>
                <span className="whitespace-nowrap font-medium text-gray-900">
                  {formatPaise(line.line_total_paise)}
                </span>
              </li>
            ))}
          </ul>

          <dl className="mt-4 space-y-2 border-t border-gray-200 pt-4 text-sm">
            <div className="flex justify-between">
              <dt className="text-gray-600">Subtotal</dt>
              <dd className="font-medium text-gray-900">{formatPaise(quote.subtotal_paise)}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-gray-600">
                Delivery
                {quote.distance_km !== null && quote.distance_km !== undefined && (
                  <span className="ml-1 text-xs text-gray-400">
                    ({quote.distance_km.toFixed(1)} km)
                  </span>
                )}
              </dt>
              <dd className="font-medium text-gray-900">
                {quote.delivery_fee_waived ? (
                  <span className="text-brand-700">Free</span>
                ) : (
                  formatPaise(quote.delivery_fee_paise)
                )}
              </dd>
            </div>
            {quote.savings_paise > 0 && (
              <div className="flex justify-between">
                <dt className="text-brand-700">You save</dt>
                <dd className="font-medium text-brand-700">
                  -{formatPaise(quote.savings_paise)}
                </dd>
              </div>
            )}
          </dl>

          <div className="mt-4 flex items-baseline justify-between border-t-2 border-gray-200 pt-4">
            <span className="text-base font-semibold text-gray-900">Total</span>
            <span className="text-2xl font-bold text-gray-900">
              {formatPaise(quote.total_paise)}
            </span>
          </div>

          {quote.delivery_fee_waived && (
            <p className="mt-2 text-xs text-brand-700">
              Free delivery applied on orders above{" "}
              {formatPaise(quote.free_delivery_threshold_paise ?? 0)}.
            </p>
          )}

          {selectedAddress && slotValue && (
            <p className="mt-4 rounded-lg bg-gray-50 px-3 py-2 text-xs text-gray-600">
              Arriving {describeSlot(delivery.slots, slotValue)} at {selectedAddress.label},{" "}
              {selectedAddress.area ?? selectedAddress.city}.
            </p>
          )}

          {blockingReason && (
            <Alert tone="warning" className="mt-4">
              {blockingReason}
            </Alert>
          )}

          <Button
            fullWidth
            size="lg"
            className="mt-5"
            loading={placing || quoting}
            disabled={Boolean(blockingReason) || placing || quoting}
            onClick={() => void placeOrder()}
          >
            {payment === "razorpay"
              ? `Pay ${formatPaise(quote.total_paise)}`
              : `Place order \u00b7 ${formatPaise(quote.total_paise)}`}
          </Button>

          <p className="mt-3 text-center text-xs text-gray-500">
            {payment === "razorpay"
              ? "You will be taken to Razorpay to complete the payment."
              : "Please have the exact amount ready if you can."}
          </p>
        </div>
      </aside>
    </div>
  );
}

function pickDefaultAddress(addresses: AddressPublic[]): number | null {
  const serviceable = addresses.filter((address) => address.is_serviceable);
  const preferred = serviceable.find((address) => address.is_default) ?? serviceable[0];
  return preferred?.id ?? addresses[0]?.id ?? null;
}

/** The single most useful thing stopping this order, in the order it matters. */
function firstBlockingReason(quote: QuotePublic, slotValue: string): string | null {
  const priority = [
    "store_closed",
    "cart_empty",
    "item_unavailable",
    "below_minimum_order",
    "address_required",
    "address_not_serviceable",
  ];

  for (const code of priority) {
    const blocker = quote.blockers.find((candidate) => candidate.code === code);
    if (blocker) return blocker.message;
  }

  if (!slotValue) return "Please choose a delivery slot.";
  if ((quote.available_payment_methods ?? []).length === 0) {
    return "No payment method is available right now. Please call the store.";
  }
  return null;
}

function describeSlot(slots: DeliverySlotPublic[], value: string): string {
  const slot = slots.find((candidate) => candidate.value === value);
  if (!slot) return "in your chosen slot";

  const date = new Date(`${slot.date}T00:00:00`);
  const day = date.toLocaleDateString("en-IN", {
    weekday: "short",
    day: "numeric",
    month: "short",
  });
  return `${day}, ${slot.label}`;
}

function SlotPicker({
  slots,
  value,
  onChange,
}: {
  slots: DeliverySlotPublic[];
  value: string;
  onChange: (value: string) => void;
}) {
  const byDate = new Map<string, DeliverySlotPublic[]>();
  for (const slot of slots) {
    byDate.set(slot.date, [...(byDate.get(slot.date) ?? []), slot]);
  }

  return (
    <div className="mt-4 space-y-4">
      {[...byDate.entries()].map(([date, daySlots]) => (
        <fieldset key={date}>
          <legend className="mb-2 text-sm font-medium text-gray-900">
            {new Date(`${date}T00:00:00`).toLocaleDateString("en-IN", {
              weekday: "long",
              day: "numeric",
              month: "long",
            })}
          </legend>
          <div className="grid gap-2 sm:grid-cols-2">
            {daySlots.map((slot) => (
              <label
                key={slot.value}
                className={cn(
                  "flex cursor-pointer items-center gap-3 rounded-lg border p-3 text-sm transition-colors",
                  slot.value === value
                    ? "border-brand-600 bg-brand-50 ring-1 ring-brand-600"
                    : "border-gray-300 hover:border-gray-400",
                )}
              >
                <input
                  type="radio"
                  name="slot"
                  value={slot.value}
                  checked={slot.value === value}
                  onChange={() => onChange(slot.value)}
                  className="h-4 w-4 border-gray-300 text-brand-600 focus:ring-brand-500"
                />
                <span className="text-gray-900">{slot.label}</span>
              </label>
            ))}
          </div>
        </fieldset>
      ))}
    </div>
  );
}

function PaymentOption({
  icon: Icon,
  title,
  description,
  value,
  checked,
  disabled,
  disabledReason,
  onSelect,
}: {
  icon: typeof CreditCard;
  title: string;
  description: string;
  value: string;
  checked: boolean;
  disabled?: boolean;
  disabledReason?: string;
  onSelect: () => void;
}) {
  return (
    <label
      className={cn(
        "flex gap-3 rounded-lg border p-3 transition-colors",
        disabled
          ? "cursor-not-allowed border-gray-200 bg-gray-50 opacity-70"
          : "cursor-pointer",
        !disabled && checked
          ? "border-brand-600 bg-brand-50 ring-1 ring-brand-600"
          : !disabled && "border-gray-300 hover:border-gray-400",
      )}
    >
      <input
        type="radio"
        name="payment_method"
        value={value}
        checked={checked}
        disabled={disabled}
        onChange={onSelect}
        className="mt-1 h-4 w-4 border-gray-300 text-brand-600 focus:ring-brand-500"
      />
      <span className="flex-1">
        <span className="flex items-center gap-2 text-sm font-medium text-gray-900">
          <Icon className="h-4 w-4 text-brand-600" aria-hidden="true" />
          {title}
        </span>
        <span className="mt-0.5 block text-xs text-gray-600">
          {disabled ? disabledReason : description}
        </span>
      </span>
    </label>
  );
}
