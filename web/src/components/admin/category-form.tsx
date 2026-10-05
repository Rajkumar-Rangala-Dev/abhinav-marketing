"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/form";
import { browserFetch } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/client";
import type { CategoryAdmin } from "@/lib/api/types";

import { ImageUpload } from "./image-upload";

/**
 * Create or edit a category.
 *
 * The slug is deliberately not editable. It is generated from the name on the
 * API side and is part of every storefront URL for the category, so letting it
 * be retyped would quietly break links that customers have already shared.
 * Renaming a category keeps the original slug for the same reason.
 */
export function CategoryForm({ category }: { category?: CategoryAdmin }) {
  const router = useRouter();
  const editing = Boolean(category);

  const [name, setName] = useState(category?.name ?? "");
  const [description, setDescription] = useState(category?.description ?? "");
  const [imageUrl, setImageUrl] = useState<string | null>(category?.image_url ?? null);
  const [sortOrder, setSortOrder] = useState(String(category?.sort_order ?? 0));
  const [isActive, setIsActive] = useState(category?.is_active ?? true);

  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function validate(): string | null {
    if (name.trim().length < 2) return "Give the category a name of at least two characters.";
    const order = Number(sortOrder);
    if (!Number.isInteger(order) || order < 0 || order > 9999) {
      return "Position must be a whole number between 0 and 9999.";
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

    // Only the fields this form owns are sent. The API treats a PATCH as
    // "change what I mention", so omitting the slug leaves it alone.
    const body = {
      name: name.trim(),
      description: description.trim() || null,
      image_url: imageUrl,
      sort_order: Number(sortOrder),
      is_active: isActive,
    };

    try {
      const saved = await browserFetch<CategoryAdmin>(
        editing ? `/admin/categories/${category!.id}` : "/admin/categories",
        { method: editing ? "PATCH" : "POST", body },
      );
      toast.success(editing ? "Category updated" : `${saved.name} added`);
      router.push("/admin/categories");
      router.refresh();
    } catch (cause) {
      setError(
        cause instanceof ApiError ? cause.message : "The category could not be saved.",
      );
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="space-y-6">
      {error && <Alert tone="error">{error}</Alert>}

      <section className="space-y-4 rounded-xl border border-gray-200 bg-white p-5">
        <div className="grid gap-4 sm:grid-cols-2">
          <Input
            label="Category name"
            name="name"
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="Mushrooms"
            maxLength={80}
            required
          />
          <Input
            label="Position"
            name="sort_order"
            type="number"
            min="0"
            max="9999"
            value={sortOrder}
            onChange={(event) => setSortOrder(event.target.value)}
            hint="Lower numbers come first. Leave gaps of 10 so you can slot one in later."
          />
        </div>

        <Textarea
          label="Description"
          name="description"
          value={description}
          onChange={(event) => setDescription(event.target.value)}
          rows={3}
          placeholder="Farm-fresh mushrooms, picked and packed the same morning."
          hint="Shown on the category page. Optional."
        />

        <ImageUpload value={imageUrl} onChange={setImageUrl} />

        {editing && (
          <p className="text-xs text-gray-500">
            Web address: <code className="text-gray-700">/products?category={category!.slug}</code>
            . This stays the same when you rename the category, so existing links keep working.
          </p>
        )}

        <div className="border-t border-gray-100 pt-4">
          <label className="flex cursor-pointer items-start gap-2">
            <input
              type="checkbox"
              checked={isActive}
              onChange={(event) => setIsActive(event.target.checked)}
              className="mt-0.5 h-4 w-4 rounded border-gray-300 text-brand-600 focus:ring-brand-500"
            />
            <span>
              <span className="block text-sm font-medium text-gray-900">
                Show in the shop
              </span>
              <span className="block text-xs text-gray-500">
                Hidden categories keep their products, but customers cannot browse them.
              </span>
            </span>
          </label>
        </div>
      </section>

      <div className="flex flex-wrap gap-3">
        <Button onClick={() => void save()} loading={saving} size="lg">
          {editing ? "Save changes" : "Add category"}
        </Button>
        <Button
          variant="outline"
          size="lg"
          onClick={() => router.push("/admin/categories")}
        >
          Cancel
        </Button>
      </div>
    </div>
  );
}
