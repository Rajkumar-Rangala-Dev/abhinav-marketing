"use client";

import { Plus, Trash2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input, Select, Textarea } from "@/components/ui/form";
import { browserFetch } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/client";
import type { CategoryAdmin, ProductAdmin } from "@/lib/api/types";

import { ImageUpload } from "./image-upload";

const UNITS = [
  { value: "g", label: "grams (g)" },
  { value: "kg", label: "kilograms (kg)" },
  { value: "ml", label: "millilitres (ml)" },
  { value: "l", label: "litres (l)" },
  { value: "piece", label: "pieces" },
  { value: "packet", label: "packets" },
  { value: "dozen", label: "dozen" },
  { value: "bundle", label: "bundles" },
];

interface VariantDraft {
  id: number | null;
  label: string;
  unit: string;
  unit_value: string;
  price: string;
  mrp: string;
  stock: string;
  low_stock_threshold: string;
  max_order_qty: string;
  is_active: boolean;
}

function emptyVariant(): VariantDraft {
  return {
    id: null,
    label: "",
    unit: "g",
    unit_value: "",
    price: "",
    mrp: "",
    stock: "0",
    low_stock_threshold: "5",
    max_order_qty: "20",
    is_active: true,
  };
}

function toDraft(variant: ProductAdmin["variants"][number]): VariantDraft {
  return {
    id: variant.id,
    label: variant.label,
    unit: variant.unit,
    unit_value: String(variant.unit_value),
    price: (variant.price_paise / 100).toString(),
    mrp: variant.mrp_paise ? (variant.mrp_paise / 100).toString() : "",
    stock: String(variant.stock_qty),
    low_stock_threshold: String(variant.low_stock_threshold),
    max_order_qty: String(variant.max_order_qty),
    is_active: variant.is_active,
  };
}

const toPaise = (rupees: string): number => Math.round(Number(rupees) * 100);

/**
 * Create or edit a product and its pack sizes.
 *
 * Prices are typed in rupees, because that is how the shop thinks, and converted
 * to paise on the way out. On edit, only the pack sizes shown are sent, and the
 * API leaves anything omitted alone.
 */
export function ProductForm({
  categories,
  product,
}: {
  categories: CategoryAdmin[];
  product?: ProductAdmin;
}) {
  const router = useRouter();
  const editing = Boolean(product);

  const [name, setName] = useState(product?.name ?? "");
  const [categoryId, setCategoryId] = useState(
    String(product?.category_id ?? categories[0]?.id ?? ""),
  );
  const [shortDescription, setShortDescription] = useState(product?.short_description ?? "");
  const [description, setDescription] = useState(product?.description ?? "");
  const [brand, setBrand] = useState(product?.brand ?? "");
  const [origin, setOrigin] = useState(product?.origin ?? "");
  const [imageUrl, setImageUrl] = useState<string | null>(product?.image_url ?? null);
  const [isActive, setIsActive] = useState(product?.is_active ?? true);
  const [isFeatured, setIsFeatured] = useState(product?.is_featured ?? false);
  const [variants, setVariants] = useState<VariantDraft[]>(
    product ? product.variants.map(toDraft) : [emptyVariant()],
  );

  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function updateVariant(index: number, patch: Partial<VariantDraft>) {
    setVariants((current) =>
      current.map((variant, position) =>
        position === index ? { ...variant, ...patch } : variant,
      ),
    );
  }

  function validate(): string | null {
    if (name.trim().length < 2) return "Give the product a name.";
    if (!categoryId) return "Choose a category.";
    if (variants.length === 0) return "Add at least one pack size.";

    for (const [index, variant] of variants.entries()) {
      const position = index + 1;
      if (!variant.label.trim()) return `Pack size ${position} needs a label, such as "500 g".`;
      if (!Number(variant.unit_value)) return `Pack size ${position} needs a size.`;
      if (!Number(variant.price)) return `Pack size ${position} needs a price.`;
      if (variant.mrp && toPaise(variant.mrp) < toPaise(variant.price)) {
        return `Pack size ${position}: MRP cannot be lower than the price.`;
      }
    }

    const labels = variants.map((variant) => variant.label.trim().toLowerCase());
    if (new Set(labels).size !== labels.length) {
      return "Each pack size needs a different label.";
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

    const variantPayload = variants.map((variant, index) => ({
      ...(variant.id ? { id: variant.id } : {}),
      label: variant.label.trim(),
      unit: variant.unit,
      unit_value: Number(variant.unit_value),
      price_paise: toPaise(variant.price),
      mrp_paise: variant.mrp ? toPaise(variant.mrp) : null,
      stock_qty: Number(variant.stock) || 0,
      low_stock_threshold: Number(variant.low_stock_threshold) || 0,
      max_order_qty: Number(variant.max_order_qty) || 20,
      is_active: variant.is_active,
      sort_order: index * 10,
    }));

    const body = {
      name: name.trim(),
      category_id: Number(categoryId),
      short_description: shortDescription.trim() || null,
      description: description.trim() || null,
      brand: brand.trim() || null,
      origin: origin.trim() || null,
      image_url: imageUrl,
      is_active: isActive,
      is_featured: isFeatured,
      variants: variantPayload,
    };

    try {
      const saved = await browserFetch<ProductAdmin>(
        editing ? `/admin/products/${product!.id}` : "/admin/products",
        { method: editing ? "PATCH" : "POST", body },
      );
      toast.success(editing ? "Product updated" : `${saved.name} is now in your catalog`);
      router.push(`/admin/products/${saved.id}`);
      router.refresh();
    } catch (cause) {
      setError(
        cause instanceof ApiError ? cause.message : "The product could not be saved.",
      );
    } finally {
      setSaving(false);
    }
  }

  async function removeVariant(index: number) {
    const variant = variants[index]!;

    // An unsaved row just disappears; a saved one has to go through the API, which
    // deactivates it instead of deleting when past orders reference it.
    if (variant.id && product) {
      if (!window.confirm(`Remove the ${variant.label} pack?`)) return;
      try {
        const result = await browserFetch<{ message: string }>(
          `/admin/products/${product.id}/variants/${variant.id}`,
          { method: "DELETE" },
        );
        toast.success(result.message);
        router.refresh();
      } catch (cause) {
        toast.error(
          cause instanceof ApiError ? cause.message : "That pack size could not be removed.",
        );
        return;
      }
    }

    setVariants((current) => current.filter((_, position) => position !== index));
  }

  return (
    <div className="space-y-6">
      {error && <Alert tone="error">{error}</Alert>}

      <section className="space-y-4 rounded-xl border border-gray-200 bg-white p-5">
        <h2 className="text-base font-semibold text-gray-900">Details</h2>

        <div className="grid gap-4 sm:grid-cols-2">
          <Input
            label="Product name"
            name="name"
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="Button Mushrooms"
            required
          />
          <Select
            label="Category"
            name="category_id"
            value={categoryId}
            onChange={(event) => setCategoryId(event.target.value)}
          >
            {categories.map((category) => (
              <option key={category.id} value={category.id}>
                {category.name}
              </option>
            ))}
          </Select>
        </div>

        <Input
          label="Short description"
          name="short_description"
          value={shortDescription}
          onChange={(event) => setShortDescription(event.target.value)}
          placeholder="Fresh white button mushrooms, firm and clean."
          hint="One line, shown on the product card."
          maxLength={300}
        />

        <Textarea
          label="Full description"
          name="description"
          value={description}
          onChange={(event) => setDescription(event.target.value)}
          rows={5}
          placeholder="What it tastes like, how to cook it, how to store it."
        />

        <div className="grid gap-4 sm:grid-cols-2">
          <Input
            label="Brand"
            name="brand"
            value={brand}
            onChange={(event) => setBrand(event.target.value)}
            placeholder="Abhinav Farms"
          />
          <Input
            label="Where it comes from"
            name="origin"
            value={origin}
            onChange={(event) => setOrigin(event.target.value)}
            placeholder="Local farms, Visakhapatnam district"
          />
        </div>

        <ImageUpload value={imageUrl} onChange={setImageUrl} />

        <div className="flex flex-wrap gap-6 border-t border-gray-100 pt-4">
          <Checkbox
            label="Listed in the shop"
            checked={isActive}
            onChange={setIsActive}
            hint="Unlisted products stay in past orders but customers cannot see them."
          />
          <Checkbox
            label="Show as featured"
            checked={isFeatured}
            onChange={setIsFeatured}
            hint="Featured products appear on the home page."
          />
        </div>
      </section>

      <section className="space-y-4 rounded-xl border border-gray-200 bg-white p-5">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-gray-900">Pack sizes</h2>
            <p className="text-sm text-gray-600">
              Each pack size has its own price and stock. Customers pick one of these.
            </p>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => setVariants((current) => [...current, emptyVariant()])}
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            Add pack size
          </Button>
        </div>

        <ul className="space-y-4">
          {variants.map((variant, index) => (
            <li
              key={variant.id ?? `new-${index}`}
              className="rounded-lg border border-gray-200 bg-gray-50 p-4"
            >
              <div className="mb-3 flex items-center justify-between">
                <p className="text-sm font-medium text-gray-900">
                  {variant.label || `Pack size ${index + 1}`}
                  {variant.id === null && (
                    <span className="ml-2 rounded bg-brand-100 px-1.5 py-0.5 text-xs text-brand-800">
                      new
                    </span>
                  )}
                </p>
                {variants.length > 1 && (
                  <button
                    type="button"
                    onClick={() => void removeVariant(index)}
                    className="rounded p-1 text-gray-400 hover:bg-gray-200 hover:text-red-600"
                  >
                    <Trash2 className="h-4 w-4" aria-hidden="true" />
                    <span className="sr-only">Remove this pack size</span>
                  </button>
                )}
              </div>

              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <Input
                  label="Label"
                  value={variant.label}
                  onChange={(event) => updateVariant(index, { label: event.target.value })}
                  placeholder="500 g"
                  required
                />
                <Select
                  label="Unit"
                  value={variant.unit}
                  onChange={(event) => updateVariant(index, { unit: event.target.value })}
                >
                  {UNITS.map((unit) => (
                    <option key={unit.value} value={unit.value}>
                      {unit.label}
                    </option>
                  ))}
                </Select>
                <Input
                  label="Size"
                  type="number"
                  step="0.001"
                  min="0.001"
                  value={variant.unit_value}
                  onChange={(event) => updateVariant(index, { unit_value: event.target.value })}
                  placeholder="500"
                  required
                />
                <Input
                  label="Stock"
                  type="number"
                  min="0"
                  value={variant.stock}
                  onChange={(event) => updateVariant(index, { stock: event.target.value })}
                />
                <Input
                  label="Price (&#8377;)"
                  type="number"
                  step="0.01"
                  min="0.01"
                  value={variant.price}
                  onChange={(event) => updateVariant(index, { price: event.target.value })}
                  placeholder="99"
                  required
                />
                <Input
                  label="MRP (&#8377;)"
                  type="number"
                  step="0.01"
                  min="0"
                  value={variant.mrp}
                  onChange={(event) => updateVariant(index, { mrp: event.target.value })}
                  placeholder="120"
                  hint="Optional, shown struck through."
                />
                <Input
                  label="Warn below"
                  type="number"
                  min="0"
                  value={variant.low_stock_threshold}
                  onChange={(event) =>
                    updateVariant(index, { low_stock_threshold: event.target.value })
                  }
                />
                <Input
                  label="Max per order"
                  type="number"
                  min="1"
                  value={variant.max_order_qty}
                  onChange={(event) =>
                    updateVariant(index, { max_order_qty: event.target.value })
                  }
                />
              </div>

              <div className="mt-3">
                <Checkbox
                  label="Available to buy"
                  checked={variant.is_active}
                  onChange={(checked) => updateVariant(index, { is_active: checked })}
                />
              </div>
            </li>
          ))}
        </ul>
      </section>

      <div className="flex flex-wrap gap-3">
        <Button onClick={() => void save()} loading={saving} size="lg">
          {editing ? "Save changes" : "Add product"}
        </Button>
        <Button variant="outline" size="lg" onClick={() => router.push("/admin/products")}>
          Cancel
        </Button>
      </div>
    </div>
  );
}

function Checkbox({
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
