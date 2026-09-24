"use client";

import { ImagePlus, Loader2, X } from "lucide-react";
import Image from "next/image";
import { useRef, useState } from "react";

import { browserFetch } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/client";
import type { UploadSignatureResponse } from "@/lib/api/types";

const MAX_BYTES = 5 * 1024 * 1024;
const ACCEPTED = ["image/jpeg", "image/png", "image/webp"];

/**
 * Product photo upload.
 *
 * The file goes straight from the browser to Cloudinary using a signature from our
 * API, so a large photo on a slow connection never occupies a request thread of
 * ours. Only the resulting URL comes back to be saved on the product.
 */
export function ImageUpload({
  value,
  onChange,
  label = "Product photo",
}: {
  value: string | null;
  onChange: (url: string | null) => void;
  label?: string;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function upload(file: File) {
    setError(null);

    if (!ACCEPTED.includes(file.type)) {
      setError("Please choose a JPG, PNG or WebP image.");
      return;
    }
    if (file.size > MAX_BYTES) {
      setError("That image is larger than 5 MB. Please choose a smaller one.");
      return;
    }

    setUploading(true);
    try {
      const signature = await browserFetch<UploadSignatureResponse>(
        "/admin/uploads/signature",
        { method: "POST", body: { folder: "products" } },
      );

      const form = new FormData();
      form.append("file", file);
      form.append("api_key", signature.api_key);
      form.append("timestamp", String(signature.timestamp));
      form.append("signature", signature.signature);
      form.append("folder", signature.folder);

      const response = await fetch(signature.upload_url, { method: "POST", body: form });
      if (!response.ok) throw new Error("Cloudinary rejected the upload.");

      const payload = (await response.json()) as { secure_url?: string };
      if (!payload.secure_url) throw new Error("The upload did not return an image URL.");

      onChange(payload.secure_url);
    } catch (cause) {
      setError(
        cause instanceof ApiError
          ? cause.message
          : "The image could not be uploaded. You can paste an image URL instead.",
      );
    } finally {
      setUploading(false);
    }
  }

  return (
    <div>
      <span className="mb-1.5 block text-sm font-medium text-gray-900">{label}</span>

      <div className="flex items-start gap-4">
        <div className="relative h-24 w-24 shrink-0 overflow-hidden rounded-lg border border-gray-200 bg-gray-50">
          {value ? (
            <>
              <Image src={value} alt="" fill sizes="96px" className="object-cover" />
              <button
                type="button"
                onClick={() => onChange(null)}
                className="absolute right-1 top-1 rounded-full bg-white/90 p-1 text-gray-600 shadow hover:text-red-600"
              >
                <X className="h-3.5 w-3.5" aria-hidden="true" />
                <span className="sr-only">Remove photo</span>
              </button>
            </>
          ) : (
            <div className="flex h-full items-center justify-center text-gray-300">
              <ImagePlus className="h-8 w-8" aria-hidden="true" />
            </div>
          )}
        </div>

        <div className="min-w-0 flex-1 space-y-2">
          <input
            ref={inputRef}
            type="file"
            accept={ACCEPTED.join(",")}
            className="sr-only"
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) void upload(file);
              event.target.value = "";
            }}
          />

          <button
            type="button"
            onClick={() => inputRef.current?.click()}
            disabled={uploading}
            className="inline-flex h-9 items-center gap-2 rounded-lg border border-gray-300 bg-white px-3 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50"
          >
            {uploading ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : (
              <ImagePlus className="h-4 w-4" aria-hidden="true" />
            )}
            {uploading ? "Uploading..." : value ? "Replace photo" : "Upload photo"}
          </button>

          <input
            type="url"
            value={value ?? ""}
            onChange={(event) => onChange(event.target.value || null)}
            placeholder="...or paste an image URL"
            className="h-9 w-full rounded-lg border border-gray-300 px-3 text-sm focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/30"
            aria-label="Image URL"
          />

          <p className="text-xs text-gray-500">JPG, PNG or WebP, up to 5 MB.</p>
          {error && <p className="text-xs font-medium text-red-600">{error}</p>}
        </div>
      </div>
    </div>
  );
}
