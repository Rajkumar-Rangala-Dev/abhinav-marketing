import { AlertTriangle, CheckCircle2, Info, XCircle } from "lucide-react";

import { cn } from "@/lib/utils";

type Tone = "error" | "success" | "warning" | "info";

const TONES: Record<
  Tone,
  { wrapper: string; icon: typeof Info; iconColor: string; role: "alert" | "status" }
> = {
  error: {
    wrapper: "border-red-200 bg-red-50 text-red-800",
    icon: XCircle,
    iconColor: "text-red-500",
    role: "alert",
  },
  success: {
    wrapper: "border-emerald-200 bg-emerald-50 text-emerald-800",
    icon: CheckCircle2,
    iconColor: "text-emerald-500",
    role: "status",
  },
  warning: {
    wrapper: "border-accent-200 bg-accent-50 text-accent-700",
    icon: AlertTriangle,
    iconColor: "text-accent-500",
    role: "alert",
  },
  info: {
    wrapper: "border-sky-200 bg-sky-50 text-sky-800",
    icon: Info,
    iconColor: "text-sky-500",
    role: "status",
  },
};

export interface AlertProps {
  tone?: Tone;
  title?: string;
  children?: React.ReactNode;
  className?: string;
}

/**
 * Inline message.
 *
 * Errors use role="alert" so they are announced immediately; confirmations use
 * role="status", which is polite and does not interrupt.
 */
export function Alert({ tone = "info", title, children, className }: AlertProps) {
  const { wrapper, icon: Icon, iconColor, role } = TONES[tone];

  return (
    <div
      role={role}
      className={cn("flex gap-3 rounded-lg border px-4 py-3 text-sm", wrapper, className)}
    >
      <Icon className={cn("mt-0.5 h-4 w-4 shrink-0", iconColor)} aria-hidden="true" />
      <div className="min-w-0">
        {title && <p className="font-semibold">{title}</p>}
        {children && <div className={cn(title && "mt-0.5")}>{children}</div>}
      </div>
    </div>
  );
}
