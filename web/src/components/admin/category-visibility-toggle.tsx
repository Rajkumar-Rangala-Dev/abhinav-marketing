"use client";

import { Eye, EyeOff } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { browserFetch } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/client";
import type { CategoryAdmin } from "@/lib/api/types";

/**
 * Show or hide a category in the shop.
 *
 * Hiding goes through PATCH rather than DELETE on purpose. DELETE refuses while
 * the category holds any product, which is the right guard for removing one but
 * makes it impossible to simply take a stocked category off the shop front for a
 * season. PATCH sets is_active and leaves the products alone.
 */
export function CategoryVisibilityToggle({
  categoryId,
  isActive,
  name,
}: {
  categoryId: number;
  isActive: boolean;
  name: string;
}) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);

  async function toggle() {
    setBusy(true);
    try {
      await browserFetch<CategoryAdmin>(`/admin/categories/${categoryId}`, {
        method: "PATCH",
        body: { is_active: !isActive },
      });
      toast.success(isActive ? `${name} is hidden` : `${name} is live in the shop`);
      router.refresh();
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : "That could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Button
      variant={isActive ? "outline" : "primary"}
      size="sm"
      loading={busy}
      onClick={() => void toggle()}
    >
      {isActive ? (
        <>
          <EyeOff className="h-4 w-4" aria-hidden="true" />
          Hide
        </>
      ) : (
        <>
          <Eye className="h-4 w-4" aria-hidden="true" />
          Show in shop
        </>
      )}
    </Button>
  );
}
