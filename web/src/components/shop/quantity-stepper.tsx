"use client";

import { Minus, Plus } from "lucide-react";

import { cn } from "@/lib/utils";

export interface QuantityStepperProps {
  value: number;
  onChange: (value: number) => void;
  min?: number;
  max: number;
  disabled?: boolean;
  size?: "sm" | "md";
  label?: string;
}

/**
 * Quantity control clamped to what is actually available.
 *
 * The current value is announced politely so a screen-reader user hears the new
 * quantity after pressing plus or minus.
 */
export function QuantityStepper({
  value,
  onChange,
  min = 1,
  max,
  disabled = false,
  size = "md",
  label = "Quantity",
}: QuantityStepperProps) {
  const clamp = (next: number) => Math.min(Math.max(next, min), Math.max(max, min));
  const buttonSize = size === "sm" ? "h-8 w-8" : "h-10 w-10";

  return (
    <div
      className={cn(
        "inline-flex items-center rounded-lg border border-gray-300 bg-white",
        disabled && "opacity-50",
      )}
    >
      <button
        type="button"
        onClick={() => onChange(clamp(value - 1))}
        disabled={disabled || value <= min}
        className={cn(
          "flex items-center justify-center rounded-l-lg text-gray-600 transition-colors",
          "hover:bg-gray-50 disabled:cursor-not-allowed disabled:text-gray-300 disabled:hover:bg-white",
          buttonSize,
        )}
      >
        <Minus className="h-4 w-4" aria-hidden="true" />
        <span className="sr-only">Decrease {label.toLowerCase()}</span>
      </button>

      <output
        aria-live="polite"
        className={cn(
          "min-w-10 px-1 text-center text-sm font-medium tabular-nums text-gray-900",
          size === "sm" && "min-w-8",
        )}
      >
        <span className="sr-only">{label}: </span>
        {value}
      </output>

      <button
        type="button"
        onClick={() => onChange(clamp(value + 1))}
        disabled={disabled || value >= max}
        className={cn(
          "flex items-center justify-center rounded-r-lg text-gray-600 transition-colors",
          "hover:bg-gray-50 disabled:cursor-not-allowed disabled:text-gray-300 disabled:hover:bg-white",
          buttonSize,
        )}
      >
        <Plus className="h-4 w-4" aria-hidden="true" />
        <span className="sr-only">Increase {label.toLowerCase()}</span>
      </button>
    </div>
  );
}
