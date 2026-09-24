/**
 * Cookie names and options, shared by every runtime.
 *
 * Deliberately free of imports. Middleware runs on the Edge runtime, where
 * `next/headers` is unavailable, so it cannot import `session.ts`; both import
 * this instead.
 */

export const ACCESS_COOKIE = "am_access";
export const REFRESH_COOKIE = "am_refresh";
export const ROLE_COOKIE = "am_role";

export const SESSION_COOKIES = [ACCESS_COOKIE, REFRESH_COOKIE, ROLE_COOKIE] as const;

/** Access tokens last 30 minutes on the API; the cookie matches. */
export const ACCESS_MAX_AGE = 30 * 60;
export const REFRESH_MAX_AGE = 30 * 24 * 60 * 60;

const IS_PRODUCTION = process.env.NODE_ENV === "production";

export const BASE_COOKIE = {
  httpOnly: true,
  secure: IS_PRODUCTION,
  sameSite: "lax" as const,
  path: "/",
};

export const ACCESS_COOKIE_OPTIONS = { ...BASE_COOKIE, maxAge: ACCESS_MAX_AGE };
export const REFRESH_COOKIE_OPTIONS = { ...BASE_COOKIE, maxAge: REFRESH_MAX_AGE };
