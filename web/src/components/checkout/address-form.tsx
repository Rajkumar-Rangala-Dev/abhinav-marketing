"use client";

import { useState } from "react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form";
import { browserFetch } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/client";
import type { AddressPublic, ServiceabilityResponse } from "@/lib/api/types";
import { formatDistance, formatPaise } from "@/lib/utils";

export interface AddressFormProps {
  onSaved: (address: AddressPublic) => void;
  onCancel?: () => void;
  defaultName?: string;
  defaultPhone?: string;
}

/**
 * New delivery address, with a live serviceability check.
 *
 * The check runs when the pincode is complete, so a customer outside the delivery
 * area finds out before filling in the rest of the form rather than at the moment
 * they try to pay.
 */
export function AddressForm({ onSaved, onCancel, defaultName, defaultPhone }: AddressFormProps) {
  const [pincode, setPincode] = useState("");
  const [check, setCheck] = useState<ServiceabilityResponse | null>(null);
  const [checking, setChecking] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  async function runCheck(line1: string, code: string) {
    if (code.length !== 6 || line1.trim().length < 3) return;

    setChecking(true);
    try {
      const result = await browserFetch<ServiceabilityResponse>(
        "/addresses/check-serviceability",
        { method: "POST", body: { line1, pincode: code, city: "Visakhapatnam" } },
      );
      setCheck(result);
    } catch {
      setCheck(null);
    } finally {
      setChecking(false);
    }
  }

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);

    setSaving(true);
    setError(null);
    setFieldErrors({});

    try {
      const saved = await browserFetch<AddressPublic>("/addresses", {
        method: "POST",
        body: {
          label: String(form.get("label") ?? "Home") || "Home",
          contact_name: String(form.get("contact_name") ?? ""),
          contact_phone: String(form.get("contact_phone") ?? ""),
          line1: String(form.get("line1") ?? ""),
          line2: String(form.get("line2") ?? "") || null,
          landmark: String(form.get("landmark") ?? "") || null,
          area: String(form.get("area") ?? "") || null,
          city: String(form.get("city") ?? "Visakhapatnam"),
          pincode: String(form.get("pincode") ?? ""),
          is_default: true,
        },
      });
      onSaved(saved);
    } catch (cause) {
      if (cause instanceof ApiError) {
        setError(cause.message);
        setFieldErrors(cause.fieldErrors);
      } else {
        setError("We could not save that address. Please try again.");
      }
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="space-y-4" noValidate>
      {error && <Alert tone="error">{error}</Alert>}

      <div className="grid gap-4 sm:grid-cols-2">
        <Input
          label="Who is receiving it"
          name="contact_name"
          defaultValue={defaultName}
          autoComplete="name"
          required
          error={fieldErrors.contact_name}
        />
        <Input
          label="Mobile number"
          name="contact_phone"
          type="tel"
          inputMode="numeric"
          defaultValue={defaultPhone}
          autoComplete="tel"
          placeholder="98765 43210"
          required
          error={fieldErrors.contact_phone}
        />
      </div>

      <Input
        label="Flat, house number, building"
        name="line1"
        autoComplete="address-line1"
        placeholder="Flat 302, Sai Residency"
        required
        error={fieldErrors.line1}
        onBlur={(event) => void runCheck(event.target.value, pincode)}
      />

      <div className="grid gap-4 sm:grid-cols-2">
        <Input
          label="Street or colony"
          name="line2"
          autoComplete="address-line2"
          placeholder="Beach Road"
          error={fieldErrors.line2}
        />
        <Input
          label="Area"
          name="area"
          placeholder="MVP Colony"
          error={fieldErrors.area}
        />
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        <Input
          label="Landmark"
          name="landmark"
          placeholder="Opposite the temple"
          error={fieldErrors.landmark}
        />
        <Input
          label="City"
          name="city"
          defaultValue="Visakhapatnam"
          autoComplete="address-level2"
          required
        />
        <Input
          label="Pincode"
          name="pincode"
          inputMode="numeric"
          autoComplete="postal-code"
          maxLength={6}
          placeholder="530017"
          required
          value={pincode}
          onChange={(event) => {
            const next = event.target.value.replace(/\D/g, "").slice(0, 6);
            setPincode(next);
            if (next.length !== 6) setCheck(null);
          }}
          onBlur={(event) => {
            const line1 = (
              event.currentTarget.form?.elements.namedItem("line1") as HTMLInputElement | null
            )?.value;
            void runCheck(line1 ?? "", pincode);
          }}
          error={fieldErrors.pincode}
          hint={checking ? "Checking if we deliver there..." : undefined}
        />
      </div>

      {check && (
        <Alert
          tone={
            check.is_serviceable
              ? "success"
              : check.reason_code === "address_not_found"
                ? "warning"
                : "error"
          }
        >
          {check.message}
          {check.is_serviceable && typeof check.distance_km === "number" && (
            <span className="mt-0.5 block text-xs">
              {formatDistance(check.distance_km)}
              {typeof check.delivery_fee_paise === "number" &&
                ` \u00b7 delivery ${formatPaise(check.delivery_fee_paise)}`}
            </span>
          )}
        </Alert>
      )}

      <div className="flex flex-wrap gap-3">
        <Button type="submit" loading={saving}>
          Save address
        </Button>
        {onCancel && (
          <Button type="button" variant="outline" onClick={onCancel} disabled={saving}>
            Cancel
          </Button>
        )}
      </div>

      <p className="text-xs text-gray-500">
        We save this address so your next order takes seconds. You can change or remove it any
        time.
      </p>
    </form>
  );
}
