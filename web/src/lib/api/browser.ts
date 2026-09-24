/**
 * API calls made from the browser.
 *
 * Everything goes through `/api/proxy/*` so the access token stays in an httpOnly
 * cookie. Same error shape as the server client, so components handle failures
 * one way regardless of where they run.
 */

import { ApiError } from "./client";
import type { ApiErrorBody } from "./types";

const PROXY_BASE = "/api/proxy";

export interface BrowserRequestOptions {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: unknown;
  query?: Record<string, string | number | boolean | null | undefined>;
  signal?: AbortSignal;
}

export async function browserFetch<T>(
  path: string,
  options: BrowserRequestOptions = {},
): Promise<T> {
  const { method = "GET", body, query, signal } = options;

  const url = new URL(
    `${PROXY_BASE}${path.startsWith("/") ? path : `/${path}`}`,
    window.location.origin,
  );
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value !== null && value !== undefined && value !== "") {
        url.searchParams.set(key, String(value));
      }
    }
  }

  let response: Response;
  try {
    response = await fetch(url.toString(), {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
  } catch (cause) {
    if ((cause as Error).name === "AbortError") throw cause;
    throw new ApiError(
      0,
      "network_error",
      "We could not reach the store. Please check your connection and try again.",
    );
  }

  if (!response.ok) {
    let code = "http_error";
    let message = `Request failed with status ${response.status}.`;
    let details: Record<string, unknown> | undefined;

    try {
      const payload = (await response.json()) as Partial<ApiErrorBody>;
      if (payload?.error) {
        code = payload.error.code ?? code;
        message = payload.error.message ?? message;
        details = payload.error.details as Record<string, unknown> | undefined;
      }
    } catch {
      // Non-JSON error body: keep the generic message.
    }

    throw new ApiError(response.status, code, message, details);
  }

  if (response.status === 204 || response.headers.get("content-length") === "0") {
    return undefined as T;
  }

  return (await response.json()) as T;
}
