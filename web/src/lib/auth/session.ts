/**
 * Server-side session handling.
 *
 * Tokens live in httpOnly cookies on the web origin, so JavaScript can never read
 * them and an XSS bug cannot walk off with a customer's account. Server
 * components read the access token from the cookie jar; browser code never sees
 * it and instead calls our own `/api/proxy/*` routes, which attach it.
 *
 * Cookies can only be written from a route handler, a server action or
 * middleware, so `setSession` and `clearSession` are only callable from those.
 */

import { cookies } from "next/headers";

import { apiV1 } from "../api/origin";
import type { TokenPair, User } from "../api/types";

import {
  ACCESS_COOKIE,
  ACCESS_MAX_AGE,
  BASE_COOKIE,
  REFRESH_COOKIE,
  REFRESH_MAX_AGE,
  ROLE_COOKIE,
  SESSION_COOKIES,
} from "./cookies";

export { ACCESS_COOKIE, REFRESH_COOKIE, ROLE_COOKIE };

export interface Session {
  accessToken: string;
  role: string | null;
}

/** The current session, or null when signed out. */
export async function getSession(): Promise<Session | null> {
  const jar = await cookies();
  const accessToken = jar.get(ACCESS_COOKIE)?.value;
  if (!accessToken) return null;

  return { accessToken, role: jar.get(ROLE_COOKIE)?.value ?? null };
}

export async function getAccessToken(): Promise<string | null> {
  return (await getSession())?.accessToken ?? null;
}

export async function getRefreshToken(): Promise<string | null> {
  const jar = await cookies();
  return jar.get(REFRESH_COOKIE)?.value ?? null;
}

/** True when the signed-in user is staff. Authorisation is still enforced by the API. */
export async function isAdmin(): Promise<boolean> {
  return (await getSession())?.role === "admin";
}

export async function setSession(tokens: {
  access_token: string;
  refresh_token: string;
  user?: User;
}): Promise<void> {
  const jar = await cookies();

  jar.set(ACCESS_COOKIE, tokens.access_token, { ...BASE_COOKIE, maxAge: ACCESS_MAX_AGE });
  jar.set(REFRESH_COOKIE, tokens.refresh_token, { ...BASE_COOKIE, maxAge: REFRESH_MAX_AGE });

  if (tokens.user) {
    // Not httpOnly-sensitive, but kept httpOnly anyway; it only steers navigation.
    jar.set(ROLE_COOKIE, tokens.user.role, { ...BASE_COOKIE, maxAge: REFRESH_MAX_AGE });
  }
}

export async function clearSession(): Promise<void> {
  const jar = await cookies();
  for (const name of SESSION_COOKIES) {
    jar.delete({ name, path: "/" });
  }
}

/**
 * Fetch the signed-in user, or null.
 *
 * Never cached: it is per-request and must not leak between visitors.
 */
export async function getCurrentUser(): Promise<User | null> {
  const token = await getAccessToken();
  if (!token) return null;

  try {
    const response = await fetch(`${apiV1()}/auth/me`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
    if (!response.ok) return null;
    return (await response.json()) as User;
  } catch {
    // The API being briefly unreachable should not look like being signed out
    // in a way that destroys the session; callers treat null as "unknown".
    return null;
  }
}

/**
 * Exchange the refresh token for a new pair. Used by middleware.
 * Returns the new tokens, or null when the session is finished.
 */
export async function refreshTokens(
  refreshToken: string,
): Promise<{ access_token: string; refresh_token: string } | null> {
  try {
    const response = await fetch(`${apiV1()}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refreshToken }),
      cache: "no-store",
    });
    if (!response.ok) return null;

    const body = (await response.json()) as TokenPair;
    return { access_token: body.access_token, refresh_token: body.refresh_token };
  } catch {
    return null;
  }
}


