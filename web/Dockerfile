# ---------------------------------------------------------------------------
# Abhinav Marketing web - production image
#
# Three stages so neither the npm cache nor the full node_modules tree reaches
# the runtime image. The result runs the `output: "standalone"` server as a
# non-root user on the port given by PORT.
#
# Two kinds of configuration, and the difference matters:
#
#   Build time (ARG)  NEXT_PUBLIC_* values. Next.js inlines these into the
#                     browser bundle during `next build`, so setting them at
#                     `docker run` time has no effect whatsoever — a mistake
#                     that stays invisible until the browser misbehaves.
#
#   Run time  (ENV)   API_INTERNAL_URL. Where this container reaches the API.
#                     Only server-side code needs it, because the browser calls
#                     /api/proxy/* on this origin rather than the API directly.
#                     Keeping it out of the build is what makes one image
#                     deployable to any host without rebuilding.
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

# Everything the browser bundle needs, baked in here. The API's address is
# deliberately NOT among them: it is read at runtime instead.
ARG NEXT_PUBLIC_SITE_URL
ARG NEXT_PUBLIC_RAZORPAY_KEY_ID=""
ARG NEXT_PUBLIC_STORE_PHONE
ARG NEXT_PUBLIC_STORE_EMAIL
ARG NEXT_PUBLIC_STORE_WHATSAPP=""

ENV NEXT_PUBLIC_SITE_URL=$NEXT_PUBLIC_SITE_URL \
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
    # on loopback and nothing outside the container can reach it.
    HOSTNAME=0.0.0.0 \
    PORT=8080 \
    # Overridden at run time. The default only suits a sidecar-style setup where
    # the API answers on the same host; docker-compose.prod.yml sets the service
    # name instead.
    API_INTERNAL_URL=http://localhost:8000

# `output: "standalone"` emits server.js plus only the modules actually reached
# at runtime. The static assets and public files are not included in it, so they
# are copied alongside.
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static ./.next/static
COPY --from=builder --chown=nextjs:nodejs /app/public ./public

USER nextjs

EXPOSE 8080

CMD ["node", "server.js"]
