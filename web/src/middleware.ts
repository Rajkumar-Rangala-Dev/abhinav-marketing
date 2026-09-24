import { NextResponse, type NextRequest } from "next/server";

import {
  ACCESS_COOKIE,
  ACCESS_COOKIE_OPTIONS,
  REFRESH_COOKIE,
  REFRESH_COOKIE_OPTIONS,
  ROLE_COOKIE,
  SESSION_COOKIES,
} from "@/lib/auth/cookies";

/**
 * Silent token refresh, plus a first-pass guard on protected areas.
 *
 * Access tokens are short lived. When one expires but the refresh token is still
 * good, middleware quietly swaps in a new pair, so a customer is not thrown back
 * to the sign-in page mid-checkout. Middleware is the only place outside route
 * handlers and server actions where cookies can be written on the way through.
 *
 * The role check here only avoids rendering a page the user cannot use; every
 * real authorisation decision is made by the API.
 *
 * This file runs on the Edge runtime, so it imports only `next/server` and the
 * dependency-free cookie constants. Pulling in anything that touches
 * `next/headers` breaks the bundle at runtime.
 */

const PROTECTED_PREFIXES = ["/checkout", "/orders", "/account", "/admin"];
const ADMIN_PREFIX = "/admin";
const API_V1 = `${(process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000").replace(
  /\/$/,
  "",
)}/api/v1`;

function needsSession(pathname: string): boolean {
  return PROTECTED_PREFIXES.some(
    (prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`),
  );
}

export async function middleware(request: NextRequest) {
  const { pathname, search } = request.nextUrl;

  const accessToken = request.cookies.get(ACCESS_COOKIE)?.value;
  const refreshToken = request.cookies.get(REFRESH_COOKIE)?.value;

  if (!accessToken && !refreshToken) {
    return needsSession(pathname)
      ? redirectToLogin(request, pathname + search)
      : NextResponse.next();
  }

  let response = NextResponse.next();
  const role = request.cookies.get(ROLE_COOKIE)?.value ?? null;

  if (!accessToken && refreshToken) {
    const refreshed = await refresh(refreshToken);

    if (!refreshed) {
      response = needsSession(pathname)
        ? redirectToLogin(request, pathname + search)
        : NextResponse.next();
      for (const name of SESSION_COOKIES) response.cookies.delete(name);
      return response;
    }

    response.cookies.set(ACCESS_COOKIE, refreshed.access_token, ACCESS_COOKIE_OPTIONS);
    response.cookies.set(REFRESH_COOKIE, refreshed.refresh_token, REFRESH_COOKIE_OPTIONS);
  }

  if (pathname.startsWith(ADMIN_PREFIX) && role !== "admin") {
    // Wrong audience: send them somewhere useful rather than a bare 403.
    return NextResponse.redirect(new URL("/", request.url));
  }

  return response;
}

function redirectToLogin(request: NextRequest, next: string) {
  const url = new URL("/login", request.url);
  url.searchParams.set("next", next);
  return NextResponse.redirect(url);
}

async function refresh(
  refreshToken: string,
): Promise<{ access_token: string; refresh_token: string } | null> {
  try {
    const response = await fetch(`${API_V1}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refreshToken }),
      cache: "no-store",
    });
    if (!response.ok) return null;
    const body = (await response.json()) as {
      access_token: string;
      refresh_token: string;
    };
    return { access_token: body.access_token, refresh_token: body.refresh_token };
  } catch {
    return null;
  }
}

export const config = {
  // Skip static assets and our own API proxy, which handles its own auth.
  matcher: ["/((?!_next/static|_next/image|favicon.ico|placeholders|api/).*)"],
};
