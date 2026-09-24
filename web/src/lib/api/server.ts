/**
 * API calls made from server components and server actions.
 *
 * These go straight to the API with the access token from the cookie jar, which
 * is one hop rather than two. Anything per-customer is fetched with `no-store`.
 */

import { getAccessToken } from "@/lib/auth/session";

import { apiFetch, type RequestOptions } from "./client";

export async function serverFetch<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const token = await getAccessToken();
  return apiFetch<T>(path, {
    ...options,
    token: options.token ?? token,
    cache: options.cache ?? "no-store",
  });
}

/** Returns null when the caller is not signed in, instead of throwing. */
export async function serverFetchIfSignedIn<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T | null> {
  const token = await getAccessToken();
  if (!token) return null;

  try {
    return await apiFetch<T>(path, { ...options, token, cache: "no-store" });
  } catch (error) {
    const status = (error as { status?: number }).status;
    if (status === 401 || status === 403) return null;
    throw error;
  }
}
