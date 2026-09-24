# ---------------------------------------------------------------------------
# Abhinav Marketing web - production image for Cloud Run
#
# Three stages so neither the npm cache nor the full node_modules tree reaches
# the runtime image. The result runs `next start`'s standalone server as a
# non-root user and listens on the port Cloud Run injects.
#
# NEXT_PUBLIC_* values are build arguments, not runtime environment variables.
# Next.js inlines them into the browser bundle during `next build`, so setting
# them on the Cloud Run service would have no effect at all — a mistake that is
# invisible until the browser tries to call an API at the wrong address.
# ---------------------------------------------------------------------------

# --- Stage 1: dependencies -------------------------------------------------
FROM node:24-alpine AS deps

# Next.js on Alpine needs the glibc compatibility shim.
RUN apk add --no-cache libc6-compat
WORKDIR /app

# Only the manifests, so this layer caches until dependencies actually change.
COPY package.json package-lock.json ./
RUN npm ci

# --- Stage 2: build --------------------------------------------------------
FROM node:24-alpine AS builder

RUN apk add --no-cache libc6-compat
WORKDIR /app

COPY --from=deps /app/node_modules ./node_modules
COPY . .

# Everything the browser bundle needs, baked in here.
ARG NEXT_PUBLIC_API_BASE_URL
ARG NEXT_PUBLIC_SITE_URL
ARG NEXT_PUBLIC_RAZORPAY_KEY_ID=""
ARG NEXT_PUBLIC_STORE_PHONE
ARG NEXT_PUBLIC_STORE_EMAIL
ARG NEXT_PUBLIC_STORE_WHATSAPP=""

ENV NEXT_PUBLIC_API_BASE_URL=$NEXT_PUBLIC_API_BASE_URL \
    NEXT_PUBLIC_SITE_URL=$NEXT_PUBLIC_SITE_URL \
    NEXT_PUBLIC_RAZORPAY_KEY_ID=$NEXT_PUBLIC_RAZORPAY_KEY_ID \
    NEXT_PUBLIC_STORE_PHONE=$NEXT_PUBLIC_STORE_PHONE \
    NEXT_PUBLIC_STORE_EMAIL=$NEXT_PUBLIC_STORE_EMAIL \
    NEXT_PUBLIC_STORE_WHATSAPP=$NEXT_PUBLIC_STORE_WHATSAPP \
    NEXT_TELEMETRY_DISABLED=1

RUN npm run build

# --- Stage 3: runtime ------------------------------------------------------
FROM node:24-alpine AS runtime

# -G puts the user in the nodejs group. Without it busybox's adduser falls back
# to "nogroup", and the process would not be in the group the copied files are
# chowned to.
RUN apk add --no-cache libc6-compat \
    && addgroup --system --gid 1001 nodejs \
    && adduser --system --uid 1001 -G nodejs nextjs

WORKDIR /app

ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    # The standalone server binds to HOSTNAME; without 0.0.0.0 it listens only
    # on loopback and Cloud Run's health check never succeeds.
    HOSTNAME=0.0.0.0 \
    PORT=8080

# `output: "standalone"` emits server.js plus only the modules actually reached
# at runtime. The static assets and public files are not included in it, so they
# are copied alongside.
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static ./.next/static
COPY --from=builder --chown=nextjs:nodejs /app/public ./public

USER nextjs

EXPOSE 8080

# Cloud Run sets PORT; the fallback keeps `docker run` working locally.
CMD ["node", "server.js"]
