"use client";

import { Plus, Trash2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/form";
import { browserFetch } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/client";
import type { SettingsAdmin } from "@/lib/api/types";
import { formatPaise } from "@/lib/utils";

interface TierDraft {
  max_km: string;
  fee: string;
  label: string;
}

interface SlotDraft {
  key: string;
  label: string;
  start: string;
  end: string;
}

const toPaise = (rupees: string) => Math.round(Number(rupees) * 100);
const toRupees = (paise: number) => (paise / 100).toString();

/**
 * The shop's operating rules.
 *
 * Everything here is stored in the database rather than in code, so the owner can
 * change a fee, a slot or the delivery radius without a developer. Money is typed
 * in rupees and converted to paise on save.
 */
export function SettingsForm({ settings }: { settings: SettingsAdmin }) {
  const router = useRouter();

  const [storeName, setStoreName] = useState(settings.store_name);
  const [storePhone, setStorePhone] = useState(settings.store_phone);
  const [storeEmail, setStoreEmail] = useState(settings.store_email);
  const [storeAddress, setStoreAddress] = useState(settings.store_address);

  const [latitude, setLatitude] = useState(String(settings.store_latitude));
  const [longitude, setLongitude] = useState(String(settings.store_longitude));
  const [radius, setRadius] = useState(String(settings.service_radius_km));

  const [minOrder, setMinOrder] = useState(toRupees(settings.min_order_paise));
  const [freeThreshold, setFreeThreshold] = useState(
    settings.free_delivery_threshold_paise ? toRupees(settings.free_delivery_threshold_paise) : "",
  );
  // Tiers and slots are JSONB on the API, so the generated type is an opaque
  // object. Cast through unknown to the shape the API actually stores.
  const [tiers, setTiers] = useState<TierDraft[]>(
    (
      settings.delivery_fee_tiers as unknown as {
        max_km: number;
        fee_paise: number;
        label?: string;
      }[]
    ).map((tier) => ({
      max_km: String(tier.max_km),
      fee: toRupees(tier.fee_paise),
      label: tier.label ?? "",
    })),
  );

  const [slots, setSlots] = useState<SlotDraft[]>(
    (settings.delivery_slots as unknown as SlotDraft[]).map((slot) => ({ ...slot })),
  );
  const [cutoff, setCutoff] = useState(settings.order_cutoff_time.slice(0, 5));
  const [sameDay, setSameDay] = useState(settings.same_day_delivery);
  const [daysAhead, setDaysAhead] = useState(String(settings.max_delivery_days_ahead));

  const [codEnabled, setCodEnabled] = useState(settings.cod_enabled);
  const [onlineEnabled, setOnlineEnabled] = useState(settings.online_payment_enabled);
  const [codMax, setCodMax] = useState(
    settings.cod_max_order_paise ? toRupees(settings.cod_max_order_paise) : "",
  );

  const [closedMessage, setClosedMessage] = useState(settings.closed_message);
  const [announcement, setAnnouncement] = useState(settings.announcement ?? "");

  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function validate(): string | null {
    if (!Number(radius) || Number(radius) <= 0) return "The delivery radius must be more than zero.";
    if (tiers.length === 0) return "Add at least one delivery fee tier.";

    const distances = tiers.map((tier) => Number(tier.max_km));
    if (distances.some((value) => !value || value <= 0)) {
      return "Every fee tier needs a distance greater than zero.";
    }
    if (new Set(distances).size !== distances.length) {
      return "Two fee tiers cannot cover the same distance.";
    }
    if (distances.some((value, index) => index > 0 && value <= distances[index - 1]!)) {
      return "List fee tiers from nearest to furthest.";
    }

    if (slots.length === 0) return "Add at least one delivery slot.";
    for (const slot of slots) {
      if (!slot.key.trim() || !slot.label.trim()) return "Every slot needs a key and a label.";
      if (!/^[a-z0-9_-]+$/.test(slot.key)) {
        return `Slot key "${slot.key}" may only use lower-case letters, numbers, dashes and underscores.`;
      }
      if (slot.end <= slot.start) return `The "${slot.label}" slot must end after it starts.`;
    }
    if (new Set(slots.map((slot) => slot.key)).size !== slots.length) {
      return "Each slot needs its own key.";
    }

    if (!codEnabled && !onlineEnabled) {
      return "Leave at least one payment method switched on, or customers cannot order.";
    }
    return null;
  }

  async function save() {
    const problem = validate();
    if (problem) {
      setError(problem);
      return;
    }

    setSaving(true);
    setError(null);

    try {
      await browserFetch<SettingsAdmin>("/admin/settings", {
        method: "PATCH",
        body: {
          store_name: storeName.trim(),
          store_phone: storePhone.trim(),
          store_email: storeEmail.trim(),
          store_address: storeAddress.trim(),
          store_latitude: Number(latitude),
          store_longitude: Number(longitude),
          service_radius_km: Number(radius),
          min_order_paise: toPaise(minOrder || "0"),
          free_delivery_threshold_paise: freeThreshold ? toPaise(freeThreshold) : null,
          delivery_fee_tiers: tiers.map((tier) => ({
            max_km: Number(tier.max_km),
            fee_paise: toPaise(tier.fee || "0"),
            ...(tier.label.trim() ? { label: tier.label.trim() } : {}),
          })),
          delivery_slots: slots.map((slot) => ({
            key: slot.key.trim(),
            label: slot.label.trim(),
            start: slot.start,
            end: slot.end,
          })),
          order_cutoff_time: `${cutoff}:00`,
          same_day_delivery: sameDay,
          max_delivery_days_ahead: Number(daysAhead) || 7,
          cod_enabled: codEnabled,
          online_payment_enabled: onlineEnabled,
          cod_max_order_paise: codMax ? toPaise(codMax) : null,
          closed_message: closedMessage.trim(),
          announcement: announcement.trim() || null,
        },
      });

      toast.success("Settings saved");
      router.refresh();
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Settings could not be saved.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="space-y-6">
      {error && <Alert tone="error">{error}</Alert>}

      <Section
        title="Delivery area"
        description="Distance is measured in a straight line from these coordinates. Road distance is always a little longer, so leave yourself some room."
      >
        <div className="grid gap-4 sm:grid-cols-3">
          <Input
            label="Store latitude"
            type="number"
            step="0.0001"
            value={latitude}
            onChange={(event) => setLatitude(event.target.value)}
          />
          <Input
            label="Store longitude"
            type="number"
            step="0.0001"
            value={longitude}
            onChange={(event) => setLongitude(event.target.value)}
          />
          <Input
            label="Delivery radius (km)"
            type="number"
            step="0.5"
            min="0.5"
            value={radius}
            onChange={(event) => setRadius(event.target.value)}
            hint="Addresses beyond this cannot check out."
          />
        </div>
      </Section>

      <Section
        title="Order value rules"
        description="The minimum applies to the items only, before delivery."
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <Input
            label="Minimum order (&#8377;)"
            type="number"
            step="1"
            min="0"
            value={minOrder}
            onChange={(event) => setMinOrder(event.target.value)}
          />
          <Input
            label="Free delivery above (&#8377;)"
            type="number"
            step="1"
            min="0"
            value={freeThreshold}
            onChange={(event) => setFreeThreshold(event.target.value)}
            hint="Leave empty to always charge for delivery."
          />
        </div>
      </Section>

      <Section
        title="Delivery fees by distance"
        description="Nearest first. A customer pays the fee of the first tier their distance falls within, and each boundary is inclusive."
      >
        <ul className="space-y-3">
          {tiers.map((tier, index) => (
            <li key={index} className="rounded-lg border border-gray-200 bg-gray-50 p-3">
              <div className="grid gap-3 sm:grid-cols-[1fr_1fr_1.5fr_auto] sm:items-end">
                <Input
                  label="Up to (km)"
                  type="number"
                  step="0.5"
                  min="0.5"
                  value={tier.max_km}
                  onChange={(event) =>
                    setTiers((current) =>
                      current.map((item, position) =>
                        position === index ? { ...item, max_km: event.target.value } : item,
                      ),
                    )
                  }
                />
                <Input
                  label="Fee (&#8377;)"
                  type="number"
                  step="1"
                  min="0"
                  value={tier.fee}
                  onChange={(event) =>
                    setTiers((current) =>
                      current.map((item, position) =>
                        position === index ? { ...item, fee: event.target.value } : item,
                      ),
                    )
                  }
                />
                <Input
                  label="Label (optional)"
                  value={tier.label}
                  onChange={(event) =>
                    setTiers((current) =>
                      current.map((item, position) =>
                        position === index ? { ...item, label: event.target.value } : item,
                      ),
                    )
                  }
                  placeholder="Up to 5 km"
                />
                {tiers.length > 1 && (
                  <button
                    type="button"
                    onClick={() =>
                      setTiers((current) => current.filter((_, position) => position !== index))
                    }
                    className="mb-1 rounded p-2 text-gray-400 hover:bg-gray-200 hover:text-red-600"
                  >
                    <Trash2 className="h-4 w-4" aria-hidden="true" />
                    <span className="sr-only">Remove this tier</span>
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>

        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() =>
            setTiers((current) => [...current, { max_km: "", fee: "", label: "" }])
          }
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
          Add a tier
        </Button>

        <p className="text-xs text-gray-500">
          Currently: {tiers.map((tier) => `up to ${tier.max_km || "?"} km ${formatPaise(toPaise(tier.fee || "0"))}`).join(", ")}
        </p>
      </Section>

      <Section
        title="Delivery slots and cutoff"
        description="Orders placed after the cutoff move to the following day."
      >
        <ul className="space-y-3">
          {slots.map((slot, index) => (
            <li key={index} className="rounded-lg border border-gray-200 bg-gray-50 p-3">
              <div className="grid gap-3 sm:grid-cols-[1fr_1.5fr_1fr_1fr_auto] sm:items-end">
                <Input
                  label="Key"
                  value={slot.key}
                  onChange={(event) =>
                    setSlots((current) =>
                      current.map((item, position) =>
                        position === index ? { ...item, key: event.target.value } : item,
                      ),
                    )
                  }
                  placeholder="morning"
                  hint="Used internally."
                />
                <Input
                  label="What customers see"
                  value={slot.label}
                  onChange={(event) =>
                    setSlots((current) =>
                      current.map((item, position) =>
                        position === index ? { ...item, label: event.target.value } : item,
                      ),
                    )
                  }
                  placeholder="Morning 7 AM - 10 AM"
                />
                <Input
                  label="Starts"
                  type="time"
                  value={slot.start}
                  onChange={(event) =>
                    setSlots((current) =>
                      current.map((item, position) =>
                        position === index ? { ...item, start: event.target.value } : item,
                      ),
                    )
                  }
                />
                <Input
                  label="Ends"
                  type="time"
                  value={slot.end}
                  onChange={(event) =>
                    setSlots((current) =>
                      current.map((item, position) =>
                        position === index ? { ...item, end: event.target.value } : item,
                      ),
                    )
                  }
                />
                {slots.length > 1 && (
                  <button
                    type="button"
                    onClick={() =>
                      setSlots((current) => current.filter((_, position) => position !== index))
                    }
                    className="mb-1 rounded p-2 text-gray-400 hover:bg-gray-200 hover:text-red-600"
                  >
                    <Trash2 className="h-4 w-4" aria-hidden="true" />
                    <span className="sr-only">Remove this slot</span>
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>

        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() =>
            setSlots((current) => [
              ...current,
              { key: "", label: "", start: "07:00", end: "10:00" },
            ])
          }
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
          Add a slot
        </Button>

        <div className="grid gap-4 sm:grid-cols-3">
          <Input
            label="Order cutoff"
            type="time"
            value={cutoff}
            onChange={(event) => setCutoff(event.target.value)}
            hint="After this, the earliest delivery moves on a day."
          />
          <Input
            label="Days ahead bookable"
            type="number"
            min="1"
            max="30"
            value={daysAhead}
            onChange={(event) => setDaysAhead(event.target.value)}
          />
          <div className="flex items-end">
            <Toggle
              label="Allow same-day delivery"
              checked={sameDay}
              onChange={setSameDay}
              hint="Slots that have already started are not offered."
            />
          </div>
        </div>
      </Section>

      <Section title="Payment methods">
        <div className="space-y-3">
          <Toggle
            label="Online payment (Razorpay)"
            checked={onlineEnabled}
            onChange={setOnlineEnabled}
            hint="UPI, cards and netbanking."
          />
          <Toggle
            label="Cash on delivery"
            checked={codEnabled}
            onChange={setCodEnabled}
          />
          <Input
            label="Cash on delivery limit (&#8377;)"
            type="number"
            step="1"
            min="0"
            value={codMax}
            onChange={(event) => setCodMax(event.target.value)}
            hint="Orders above this must be paid online. Leave empty for no limit."
            className="max-w-xs"
          />
        </div>
      </Section>

      <Section title="Shop details and messages">
        <div className="grid gap-4 sm:grid-cols-2">
          <Input
            label="Shop name"
            value={storeName}
            onChange={(event) => setStoreName(event.target.value)}
          />
          <Input
            label="Phone"
            value={storePhone}
            onChange={(event) => setStorePhone(event.target.value)}
          />
          <Input
            label="Email"
            type="email"
            value={storeEmail}
            onChange={(event) => setStoreEmail(event.target.value)}
          />
          <Input
            label="Address"
            value={storeAddress}
            onChange={(event) => setStoreAddress(event.target.value)}
          />
        </div>

        <Textarea
          label="Message shown when the shop is closed"
          value={closedMessage}
          onChange={(event) => setClosedMessage(event.target.value)}
          rows={2}
          hint="Customers see this at checkout while you are closed."
        />

        <Input
          label="Announcement (optional)"
          value={announcement}
          onChange={(event) => setAnnouncement(event.target.value)}
          placeholder="Ghee is back in stock this week."
        />
      </Section>

      <div className="sticky bottom-4 flex flex-wrap gap-3 rounded-xl border border-gray-200 bg-white/95 p-4 shadow-card backdrop-blur">
        <Button onClick={() => void save()} loading={saving} size="lg">
          Save settings
        </Button>
        <Button variant="outline" size="lg" onClick={() => router.refresh()} disabled={saving}>
          Discard changes
        </Button>
      </div>
    </div>
  );
}

function Section({
  title,
  description,
  children,
}: {
  title: string;
  description?: string;
  children: React.ReactNode;
}) {
  return (
    <section className="space-y-4 rounded-xl border border-gray-200 bg-white p-5">
      <div>
        <h2 className="text-base font-semibold text-gray-900">{title}</h2>
        {description && <p className="mt-1 text-sm text-gray-600">{description}</p>}
      </div>
      {children}
    </section>
  );
}

function Toggle({
  label,
  checked,
  onChange,
  hint,
}: {
  label: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
  hint?: string;
}) {
  return (
    <label className="flex cursor-pointer items-start gap-2">
      <input
        type="checkbox"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
        className="mt-0.5 h-4 w-4 rounded border-gray-300 text-brand-600 focus:ring-brand-500"
      />
      <span>
        <span className="block text-sm font-medium text-gray-900">{label}</span>
        {hint && <span className="block text-xs text-gray-500">{hint}</span>}
      </span>
    </label>
  );
}
