import { cookies } from "next/headers";
import { NextResponse, type NextRequest } from "next/server";

import { apiV1 } from "@/lib/api/origin";
import {
  ACCESS_COOKIE,
  ACCESS_COOKIE_OPTIONS,
  REFRESH_COOKIE,
  REFRESH_COOKIE_OPTIONS,
  SESSION_COOKIES,
} from "@/lib/auth/cookies";

/**
 * Thin proxy from the browser to the API.
 *
 * Client components call `/api/proxy/cart` instead of the API directly. This
 * route attaches the bearer token from the httpOnly cookie, so the token is never
 * exposed to JavaScript, and refreshes it once on a 401 so an expired token in an
 * open tab does not surface as a spurious sign-out.
 */

const FORWARDED_REQUEST_HEADERS = ["content-type", "accept"];

async function handle(request: NextRequest, path: string[]): Promise<NextResponse> {
  const jar = await cookies();
  const target = buildTarget(path, request.nextUrl.searchParams);
  const body = await readBody(request);

  let accessToken = jar.get(ACCESS_COOKIE)?.value ?? null;
  let response = await forward(request, target, body, accessToken);

  // One retry after a silent refresh, then give up and let the 401 through.
  if (response.status === 401) {
    const refreshToken = jar.get(REFRESH_COOKIE)?.value;
    if (refreshToken) {
      const refreshed = await refreshTokens(refreshToken);
      if (refreshed) {
        accessToken = refreshed.access_token;
        response = await forward(request, target, body, accessToken);

        const payload = await toNextResponse(response);
        payload.cookies.set(ACCESS_COOKIE, refreshed.access_token, ACCESS_COOKIE_OPTIONS);
        payload.cookies.set(REFRESH_COOKIE, refreshed.refresh_token, REFRESH_COOKIE_OPTIONS);
        return payload;
      }

      const payload = await toNextResponse(response);
      for (const name of SESSION_COOKIES) {
        payload.cookies.delete(name);
      }
      return payload;
    }
  }

  return toNextResponse(response);
}

function buildTarget(path: string[], params: URLSearchParams): string {
  const suffix = path.map(encodeURIComponent).join("/");
  const query = params.toString();
  return `${apiV1()}/${suffix}${query ? `?${query}` : ""}`;
}

async function readBody(request: NextRequest): Promise<string | undefined> {
  if (request.method === "GET" || request.method === "DELETE") return undefined;
  const text = await request.text();
  return text.length > 0 ? text : undefined;
}

async function forward(
  request: NextRequest,
  target: string,
  body: string | undefined,
  accessToken: string | null,
): Promise<Response> {
  const headers = new Headers();
  for (const name of FORWARDED_REQUEST_HEADERS) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  if (!headers.has("content-type") && body) headers.set("content-type", "application/json");
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);

  return fetch(target, {
    method: request.method,
    headers,
    body,
    cache: "no-store",
  });
}

async function toNextResponse(response: Response): Promise<NextResponse> {
  const text = await response.text();
  return new NextResponse(text || null, {
    status: response.status,
    headers: {
      "content-type": response.headers.get("content-type") ?? "application/json",
      // Nothing behind the proxy is cacheable: it is all per-customer.
      "cache-control": "no-store",
    },
  });
}

async function refreshTokens(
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
    return (await response.json()) as { access_token: string; refresh_token: string };
  } catch {
    return null;
  }
}

type Context = { params: Promise<{ path: string[] }> };

export async function GET(request: NextRequest, context: Context) {
  return handle(request, (await context.params).path);
}

export async function POST(request: NextRequest, context: Context) {
  return handle(request, (await context.params).path);
}

export async function PATCH(request: NextRequest, context: Context) {
  return handle(request, (await context.params).path);
}

export async function PUT(request: NextRequest, context: Context) {
  return handle(request, (await context.params).path);
}

export async function DELETE(request: NextRequest, context: Context) {
  return handle(request, (await context.params).path);
}
