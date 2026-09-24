"use client";

import { Power } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { browserFetch } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/client";
import { cn } from "@/lib/utils";

/**
 * Open / closed switch, always visible in the admin header.
 *
 * Closing the shop blocks checkout immediately, so it is confirmed first: it is
 * the one control here that stops the business taking money.
 */
export function StoreToggle({ isOpen }: { isOpen: boolean }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);

  async function toggle() {
    const closing = isOpen;
    if (
      closing &&
      !window.confirm(
        "Close the shop? Customers will not be able to check out until you reopen.",
      )
    ) {
      return;
    }

    setBusy(true);
    try {
      await browserFetch(`/admin/settings/${closing ? "close" : "open"}`, { method: "POST" });
      toast.success(closing ? "The shop is now closed" : "The shop is open for orders");
      router.refresh();
    } catch (error) {
      toast.error(
        error instanceof ApiError ? error.message : "That change could not be saved.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <button
      type="button"
      onClick={() => void toggle()}
      disabled={busy}
      aria-pressed={isOpen}
      className={cn(
        "inline-flex h-9 items-center gap-2 rounded-lg border px-3 text-sm font-medium transition-colors disabled:opacity-50",
        isOpen
          ? "border-brand-200 bg-brand-50 text-brand-800 hover:bg-brand-100"
          : "border-red-200 bg-red-50 text-red-700 hover:bg-red-100",
      )}
    >
      <span
        className={cn(
          "h-2 w-2 rounded-full",
          isOpen ? "bg-brand-500" : "bg-red-500",
        )}
        aria-hidden="true"
      />
      <Power className="h-4 w-4" aria-hidden="true" />
      <span className="hidden sm:inline">{isOpen ? "Open" : "Closed"}</span>
    </button>
  );
}
