"use server";

/**
 * Auth server actions.
 *
 * Cookies can only be written from a server action, route handler or middleware,
 * so sign-in and sign-out live here. Each action returns a plain object the form
 * renders, rather than throwing, because a wrong password is an expected outcome
 * and not an application error.
 */

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { apiFetch, ApiError } from "@/lib/api/client";
import type { MessageResponse, TokenPair, User } from "@/lib/api/types";
import { clearSession, getAccessToken, getRefreshToken, setSession } from "@/lib/auth/session";

export interface ActionResult {
  ok: boolean;
  message?: string;
  fieldErrors?: Record<string, string>;
}

function failure(error: unknown): ActionResult {
  if (error instanceof ApiError) {
    return {
      ok: false,
      message: error.message,
      fieldErrors: Object.keys(error.fieldErrors).length ? error.fieldErrors : undefined,
    };
  }
  return { ok: false, message: "Something went wrong. Please try again." };
}

/** Keep redirect targets on this site, so `?next=` cannot be used for phishing. */
function safeNext(next: string | null | undefined, fallback = "/"): string {
  if (!next || !next.startsWith("/") || next.startsWith("//")) return fallback;
  return next;
}

export async function login(formData: FormData): Promise<ActionResult> {
  const email = String(formData.get("email") ?? "").trim();
  const password = String(formData.get("password") ?? "");
  const next = safeNext(formData.get("next") as string | null);

  if (!email || !password) {
    return { ok: false, message: "Enter your email and password." };
  }

  let tokens: TokenPair;
  try {
    tokens = await apiFetch<TokenPair>("/auth/login", {
      method: "POST",
      body: { email, password },
    });
  } catch (error) {
    return failure(error);
  }

  await setSession(tokens);
  revalidatePath("/", "layout");

  // Staff land in the console; customers go where they were headed.
  const destination = tokens.user.role === "admin" && next === "/" ? "/admin" : next;
  redirect(destination);
}

export async function register(formData: FormData): Promise<ActionResult> {
  const payload = {
    name: String(formData.get("name") ?? "").trim(),
    email: String(formData.get("email") ?? "").trim(),
    password: String(formData.get("password") ?? ""),
    phone: String(formData.get("phone") ?? "").trim() || null,
  };
  const next = safeNext(formData.get("next") as string | null);

  let tokens: TokenPair;
  try {
    tokens = await apiFetch<TokenPair>("/auth/register", {
      method: "POST",
      body: payload,
    });
  } catch (error) {
    return failure(error);
  }

  await setSession(tokens);
  revalidatePath("/", "layout");
  redirect(next);
}

export async function logout(): Promise<void> {
  const refreshToken = await getRefreshToken();

  if (refreshToken) {
    try {
      await apiFetch<MessageResponse>("/auth/logout", {
        method: "POST",
        body: { refresh_token: refreshToken },
      });
    } catch {
      // Signing out locally matters more than telling the API about it.
    }
  }

  await clearSession();
  revalidatePath("/", "layout");
  redirect("/");
}

export async function requestPasswordReset(formData: FormData): Promise<ActionResult> {
  const email = String(formData.get("email") ?? "").trim();
  if (!email) return { ok: false, message: "Enter the email address on your account." };

  try {
    const response = await apiFetch<MessageResponse>("/auth/forgot-password", {
      method: "POST",
      body: { email },
    });
    return { ok: true, message: response.message };
  } catch (error) {
    return failure(error);
  }
}

export async function resetPassword(formData: FormData): Promise<ActionResult> {
  const token = String(formData.get("token") ?? "");
  const newPassword = String(formData.get("new_password") ?? "");
  const confirm = String(formData.get("confirm_password") ?? "");

  if (newPassword !== confirm) {
    return {
      ok: false,
      message: "Those passwords do not match.",
      fieldErrors: { confirm_password: "Please type the same password twice." },
    };
  }

  try {
    const response = await apiFetch<MessageResponse>("/auth/reset-password", {
      method: "POST",
      body: { token, new_password: newPassword },
    });
    return { ok: true, message: response.message };
  } catch (error) {
    return failure(error);
  }
}

export async function updateProfile(formData: FormData): Promise<ActionResult> {
  const token = await getAccessToken();
  if (!token) return { ok: false, message: "Please sign in again." };

  try {
    await apiFetch<User>("/auth/me", {
      method: "PATCH",
      token,
      body: {
        name: String(formData.get("name") ?? "").trim() || undefined,
        phone: String(formData.get("phone") ?? "").trim() || undefined,
      },
    });
    revalidatePath("/account");
    return { ok: true, message: "Your details have been saved." };
  } catch (error) {
    return failure(error);
  }
}

export async function changePassword(formData: FormData): Promise<ActionResult> {
  const token = await getAccessToken();
  if (!token) return { ok: false, message: "Please sign in again." };

  const current = String(formData.get("current_password") ?? "");
  const next = String(formData.get("new_password") ?? "");
  const confirm = String(formData.get("confirm_password") ?? "");

  if (next !== confirm) {
    return {
      ok: false,
      message: "Those passwords do not match.",
      fieldErrors: { confirm_password: "Please type the same password twice." },
    };
  }

  try {
    const response = await apiFetch<MessageResponse>("/auth/change-password", {
      method: "POST",
      token,
      body: { current_password: current, new_password: next },
    });
    return { ok: true, message: response.message };
  } catch (error) {
    return failure(error);
  }
}
