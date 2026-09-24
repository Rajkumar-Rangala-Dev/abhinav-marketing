/**
 * Where the API lives, resolved at call time rather than at build time.
 *
 * This is deliberately *not* read from `@/lib/env`, and deliberately not a
 * module-level constant.
 *
 * The browser never calls the API directly — `browserFetch` posts to
 * `/api/proxy/*` on this origin instead, so the API's address is only ever
 * needed by server code. Baking it in with `NEXT_PUBLIC_API_BASE_URL` would
 * therefore be coupling for nothing, and expensive coupling: because Next.js
 * inlines `NEXT_PUBLIC_*` during `next build`, moving the API to a new host
 * would mean rebuilding and redeploying the web app rather than editing one
 * environment variable.
 *
 * Reading `process.env` inside the function is the point. A module-level
 * constant would be evaluated once when the module is first imported, which on
 * a server start is early enough to miss nothing, but makes the value look
 * build-time to anyone reading it — and it is what pulled `env.ts`, and with it
 * the public build-time variables, into the browser bundle.
 *
 * `API_INTERNAL_URL` is preferred. `NEXT_PUBLIC_API_BASE_URL` stays as a
 * fallback so existing deployments keep working.
 */

const DEFAULT_ORIGIN = "http://localhost:8000";

/**
 * Warn once, not per request.
 *
 * Falling back to localhost in production means every page render reaches for an
 * API that isn't there, and the resulting errors say nothing about the cause.
 * This is the single most common way a deployment of this app fails, so it gets
 * its own message. Not a thrown error: `apiOrigin()` runs per request, so
 * throwing would replace a specific message with an opaque 500.
 */
let warnedAboutFallback = false;

/** The API origin, with any trailing slash removed. */
export function apiOrigin(): string {
  const configured = process.env.API_INTERNAL_URL || process.env.NEXT_PUBLIC_API_BASE_URL;

  if (!configured) {
    if (process.env.NODE_ENV === "production" && !warnedAboutFallback) {
      warnedAboutFallback = true;
      console.error(
        `[api] Neither API_INTERNAL_URL nor NEXT_PUBLIC_API_BASE_URL is set; ` +
          `falling back to ${DEFAULT_ORIGIN}. Set API_INTERNAL_URL to the address ` +
          `this container can reach the API on.`,
      );
    }
    return DEFAULT_ORIGIN;
  }

  return configured.replace(/\/$/, "");
}

/** The versioned API base, e.g. `https://api.example.com/api/v1`. */
export function apiV1(): string {
  return `${apiOrigin()}/api/v1`;
}
