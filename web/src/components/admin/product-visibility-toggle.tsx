"use client";

import { Eye, EyeOff } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { browserFetch } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/client";

/** List or unlist a product. Never deletes, so order history stays intact. */
export function ProductVisibilityToggle({
  productId,
  isActive,
}: {
  productId: number;
  isActive: boolean;
}) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);

  async function toggle() {
    setBusy(true);
    try {
      await browserFetch(
        `/admin/products/${productId}/${isActive ? "deactivate" : "activate"}`,
        { method: "POST" },
      );
      toast.success(isActive ? "Product unlisted" : "Product is live in the shop");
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
          Unlist
        </>
      ) : (
        <>
          <Eye className="h-4 w-4" aria-hidden="true" />
          List in shop
        </>
      )}
    </Button>
  );
}
