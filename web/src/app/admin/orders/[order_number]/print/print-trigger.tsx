"use client";

import { Printer } from "lucide-react";
import { useEffect } from "react";

/**
 * Opens the print dialog on arrival, and offers a button in case it is dismissed.
 * Hidden from the printed page itself.
 */
export function PrintTrigger() {
  useEffect(() => {
    const timer = setTimeout(() => window.print(), 400);
    return () => clearTimeout(timer);
  }, []);

  return (
    <div className="mb-4 flex justify-end print:hidden">
      <button
        type="button"
        onClick={() => window.print()}
        className="inline-flex h-9 items-center gap-2 rounded-lg border border-gray-300 px-3 text-sm font-medium text-gray-700 hover:bg-gray-50"
      >
        <Printer className="h-4 w-4" aria-hidden="true" />
        Print again
      </button>
    </div>
  );
}
