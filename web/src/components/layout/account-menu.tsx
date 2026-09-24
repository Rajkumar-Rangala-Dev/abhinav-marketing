"use client";

import { LogOut, Package, Settings, User as UserIcon } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { logout } from "@/app/actions/auth";
import type { User } from "@/lib/api/types";

/**
 * Account dropdown.
 *
 * Closes on Escape and on an outside click, and moves focus back to the trigger,
 * which is what a keyboard user expects from a menu.
 */
export function AccountMenu({ user }: { user: User }) {
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;

    function onPointerDown(event: MouseEvent) {
      if (!containerRef.current?.contains(event.target as Node)) setOpen(false);
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setOpen(false);
        triggerRef.current?.focus();
      }
    }

    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  const firstName = user.name.split(" ")[0];

  return (
    <div ref={containerRef} className="relative">
      <button
        ref={triggerRef}
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        aria-haspopup="menu"
        className="inline-flex h-11 items-center gap-2 rounded-lg px-3 text-sm font-medium
          text-gray-700 transition-colors hover:bg-gray-100"
      >
        <UserIcon className="h-5 w-5" aria-hidden="true" />
        <span className="hidden max-w-24 truncate sm:inline">{firstName}</span>
      </button>

      {open && (
        <div
          role="menu"
          className="absolute right-0 top-full z-50 mt-1 w-56 animate-fade-in rounded-lg border
            border-gray-200 bg-white py-1 shadow-card-hover"
        >
          <div className="border-b border-gray-100 px-3 py-2">
            <p className="truncate text-sm font-medium text-gray-900">{user.name}</p>
            <p className="truncate text-xs text-gray-500">{user.email}</p>
          </div>

          <MenuLink href="/orders" icon={Package} onNavigate={() => setOpen(false)}>
            My orders
          </MenuLink>
          <MenuLink href="/account" icon={Settings} onNavigate={() => setOpen(false)}>
            Account settings
          </MenuLink>

          <form action={logout} className="border-t border-gray-100">
            <button
              type="submit"
              role="menuitem"
              className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm text-gray-700
                hover:bg-gray-50"
            >
              <LogOut className="h-4 w-4 text-gray-400" aria-hidden="true" />
              Sign out
            </button>
          </form>
        </div>
      )}
    </div>
  );
}

function MenuLink({
  href,
  icon: Icon,
  children,
  onNavigate,
}: {
  href: string;
  icon: typeof Package;
  children: React.ReactNode;
  onNavigate: () => void;
}) {
  return (
    <Link
      href={href}
      role="menuitem"
      onClick={onNavigate}
      className="flex items-center gap-2 px-3 py-2 text-sm text-gray-700 hover:bg-gray-50"
    >
      <Icon className="h-4 w-4 text-gray-400" aria-hidden="true" />
      {children}
    </Link>
  );
}
