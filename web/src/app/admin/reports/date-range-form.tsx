"use client";

import { useRouter } from "next/navigation";

export function DateRangeForm({ start, end }: { start: string; end: string }) {
  const router = useRouter();

  function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const params = new URLSearchParams({
      start_date: String(form.get("start_date")),
      end_date: String(form.get("end_date")),
    });
    router.push(`/admin/reports?${params.toString()}`);
  }

  return (
    <form onSubmit={submit} className="flex flex-wrap items-end gap-2">
      <div>
        <label htmlFor="start_date" className="mb-1 block text-xs font-medium text-gray-600">
          From
        </label>
        <input
          id="start_date"
          name="start_date"
          type="date"
          defaultValue={start}
          max={end}
          className="h-10 rounded-lg border border-gray-300 px-3 text-sm focus:border-brand-500 focus:outline-none"
        />
      </div>
      <div>
        <label htmlFor="end_date" className="mb-1 block text-xs font-medium text-gray-600">
          To
        </label>
        <input
          id="end_date"
          name="end_date"
          type="date"
          defaultValue={end}
          className="h-10 rounded-lg border border-gray-300 px-3 text-sm focus:border-brand-500 focus:outline-none"
        />
      </div>
      <button
        type="submit"
        className="h-10 rounded-lg bg-gray-900 px-4 text-sm font-medium text-white hover:bg-gray-800"
      >
        Apply
      </button>
    </form>
  );
}
