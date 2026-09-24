import Link from "next/link";

import { buttonStyles } from "./button";

export interface EmptyStateProps {
  icon?: React.ReactNode;
  title: string;
  description?: string;
  action?: { label: string; href: string };
  children?: React.ReactNode;
}

export function EmptyState({ icon, title, description, action, children }: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-gray-300 bg-white px-6 py-14 text-center">
      {icon && (
        <div className="mb-4 text-gray-400" aria-hidden="true">
          {icon}
        </div>
      )}
      <h2 className="text-lg font-semibold text-gray-900">{title}</h2>
      {description && <p className="mt-2 max-w-md text-sm text-gray-600">{description}</p>}
      {action && (
        <Link href={action.href} className={buttonStyles({ className: "mt-6" })}>
          {action.label}
        </Link>
      )}
      {children && <div className="mt-6">{children}</div>}
    </div>
  );
}
