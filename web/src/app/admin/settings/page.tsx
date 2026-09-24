import { SettingsForm } from "@/components/admin/settings-form";
import { serverFetch } from "@/lib/api/server";
import type { SettingsAdmin } from "@/lib/api/types";

export const metadata = { title: "Settings" };

export default async function AdminSettingsPage() {
  const settings = await serverFetch<SettingsAdmin>("/admin/settings");

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-gray-900">Settings</h1>
        <p className="mt-1 text-sm text-gray-600">
          These are the rules the shop runs on. Changes take effect on the next order, with no
          redeploy needed.
        </p>
      </div>

      <SettingsForm settings={settings} />
    </div>
  );
}
