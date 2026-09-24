/**
 * HTTP client for the Abhinav Marketing API.
 *
 * One place decides how requests are made and how failures are surfaced, so
 * components never touch `fetch` or guess at error shapes. Works in both server
 * components and the browser.
 */

import { API_V1 } from "@/lib/env";

import type { ApiErrorBody } from "./types";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly fieldErrors: Record<string, string>;
  readonly details?: Record<string, unknown>;

  constructor(
    status: number,
    code: string,
    message: string,
    details?: Record<string, unknown>,
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;

    // Flatten field errors so forms can look them up by field name.
    const fields = (details?.fields as { field: string; message: string }[] | undefined) ?? [];
    this.fieldErrors = Object.fromEntries(fields.map((f) => [f.field, f.message]));
  }

  /** True when the user simply needs to sign in again. */
  get isAuthError(): boolean {
    return this.status === 401;
  }

  get isNotFound(): boolean {
    return this.status === 404;
  }

  /** True for network/5xx problems, where retrying is reasonable. */
  get isRetryable(): boolean {
    return this.status === 0 || this.status >= 500;
  }
}

export interface RequestOptions extends Omit<RequestInit, "body" | "method"> {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  /** Serialised as JSON. Use `formData` for file uploads. */
  body?: unknown;
  /** Query string values; null and undefined are dropped. */
  query?: Record<string, string | number | boolean | null | undefined>;
  /** Bearer token. Server components pass it explicitly. */
  token?: string | null;
  /** Seconds to cache in Next's data cache. `false` disables caching. */
  revalidate?: number | false;
  /** Cache tags for on-demand revalidation. */
  tags?: string[];
}

function buildUrl(path: string, query?: RequestOptions["query"]): string {
  const url = new URL(`${API_V1}${path.startsWith("/") ? path : `/${path}`}`);
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value !== null && value !== undefined && value !== "") {
        url.searchParams.set(key, String(value));
      }
    }
  }
  return url.toString();
}

async function parseError(response: Response): Promise<ApiError> {
  let code = "http_error";
  let message = `Request failed with status ${response.status}.`;
  let details: Record<string, unknown> | undefined;

  try {
    const body = (await response.json()) as Partial<ApiErrorBody>;
    if (body?.error) {
      code = body.error.code ?? code;
      message = body.error.message ?? message;
      details = body.error.details as Record<string, unknown> | undefined;
    }
  } catch {
    // A non-JSON error body (proxy timeout, HTML error page) keeps the default.
  }

  return new ApiError(response.status, code, message, details);
}

export async function apiFetch<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = "GET", body, query, token, revalidate, tags, headers, ...rest } = options;

  const requestHeaders = new Headers(headers);
  requestHeaders.set("Accept", "application/json");
  if (body !== undefined) requestHeaders.set("Content-Type", "application/json");
  if (token) requestHeaders.set("Authorization", `Bearer ${token}`);

  const next: { revalidate?: number | false; tags?: string[] } = {};
  if (revalidate !== undefined) next.revalidate = revalidate;
  if (tags) next.tags = tags;

  let response: Response;
  try {
    response = await fetch(buildUrl(path, query), {
      ...rest,
      method,
      headers: requestHeaders,
      body: body === undefined ? undefined : JSON.stringify(body),
      ...(Object.keys(next).length > 0 ? { next } : {}),
    });
  } catch (cause) {
    throw new ApiError(
      0,
      "network_error",
      "We could not reach the store right now. Please check your connection and try again.",
      { cause: String(cause) },
    );
  }

  if (!response.ok) throw await parseError(response);

  if (response.status === 204 || response.headers.get("content-length") === "0") {
    return undefined as T;
  }

  return (await response.json()) as T;
}

/** Returns null instead of throwing on 404. Handy for optional lookups. */
export async function apiFetchOrNull<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T | null> {
  try {
    return await apiFetch<T>(path, options);
  } catch (error) {
    if (error instanceof ApiError && error.isNotFound) return null;
    throw error;
  }
}

/** A user-facing message for any thrown value. */
export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong. Please try again.";
}
