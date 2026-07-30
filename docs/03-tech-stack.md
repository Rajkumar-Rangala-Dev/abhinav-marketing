# 03 — Tech Stack

Choices favor **hiring availability in India, ecosystem maturity, and proven scale**. Where two options are close, the primary is recommended and the alternative noted.

## Client Apps (iOS, Android, Web)

### Mobile — recommended: **Flutter** (single codebase → iOS + Android)
- **Why:** One team ships both platforms with near-native performance and a rich widget system for a polished, consistent UX. Fastest path for a startup building 3 apps (customer, rider, picker).
- **Alternative:** **React Native** — pick this if you want to share code/skills with a React web team.
- **When to go fully native (Swift + Kotlin):** only if you hit platform-specific performance ceilings (rare for this domain).

Recommendation: **Flutter for customer + rider + picker apps** to maximize velocity; revisit native later if needed.

### Web — **Next.js (React) + TypeScript**
- SSR/SSG for a fast, SEO-friendly customer storefront; same React ecosystem powers the **Admin/Ops console** (as a SPA/dashboard).
- **Design system:** shared component library (e.g., Tailwind + Radix/shadcn or MUI) so web + admin look consistent.
- **State/data:** TanStack Query for server state, Zustand/Redux for app state.

### Shared UX foundations
- Design tokens + component library documented in **Storybook**; Figma as source of truth.
- Maps: **Google Maps SDK** (best India coverage) with Mapbox as fallback for cost.
- Real-time: WebSocket client for live tracking; optimistic UI for cart.

## Backend

- **Primary language/runtime:** **Node.js (NestJS, TypeScript)** for most services — great for I/O-heavy APIs, huge hiring pool, shared types with the frontend.
- **Performance-critical services** (dispatch, geo, pricing compute): **Go** — low latency, high concurrency for real-time allocation and location streaming.
- **API layer:** **GraphQL (BFF)** for client apps (flexible, fewer round-trips) + **REST/gRPC** between services.
- **Alternative stack:** Java/Spring Boot or Kotlin if the team is JVM-first (both are proven at Swiggy/Zomato scale).

## Data Stores

| Purpose | Technology | Why |
|---------|-----------|-----|
| Transactional (orders, users, inventory) | **PostgreSQL** (per-service DBs) | ACID, mature, JSONB flexibility |
| Geospatial (geofence, dark-store selection, rider proximity) | **PostGIS** on Postgres + **Redis Geo** | radius/serviceability queries, fast proximity |
| Hot state, sessions, carts, locks, rate limits | **Redis** | sub-ms reads, distributed locks, pub/sub |
| Catalog search & suggestions | **Elasticsearch / OpenSearch** | typo-tolerant, faceted search |
| Event bus / streaming | **Apache Kafka** (or Redpanda) | durable, high-throughput backbone |
| Object storage (images, invoices, POD) | **S3-compatible** (AWS S3 / GCS) | cheap, scalable, CDN-friendly |
| Analytics / warehouse | **ClickHouse** or **BigQuery/Redshift** | fast reporting, demand forecasting inputs |
| Cache/CDN for media | **CloudFront/Cloudflare** | fast global asset delivery |

## Infrastructure & DevOps

- **Cloud:** **AWS** (recommended, deepest India/Hyderabad + Mumbai regions) or GCP. Deploy in **Mumbai (ap-south-1)** for lowest latency to Vizag; keep everything region-portable.
- **Containers & orchestration:** **Docker + Kubernetes (EKS)**; start with a small managed cluster, scale via HPA.
- **Service mesh (later):** Istio/Linkerd for mTLS, traffic shaping, canaries once service count grows.
- **IaC:** **Terraform** — every environment reproducible.
- **CI/CD:** GitHub Actions → build/test → containerize → deploy (staging → prod) with automated rollbacks.
- **Secrets:** AWS Secrets Manager / Vault.
- **Payments:** **Razorpay** (best India UPI/cards/netbanking) — primary; **Cashfree** as backup.
- **Comms:** **FCM + APNs** (push), **MSG91/Gupshup** (SMS/WhatsApp), SES (email).

## Observability & Quality

- **Tracing/metrics/logs:** OpenTelemetry → Prometheus + Grafana + Loki/ELK.
- **Error tracking:** Sentry (apps + backend).
- **Uptime/APM:** Grafana + synthetic checks; alerting via PagerDuty/Opsgenie.
- **Testing:** unit + integration + contract tests (Pact) between services; E2E with Playwright (web) and integration tests on Flutter; load testing with k6.

## Why this holds up at Swiggy/Zomato scale

- Stateless services + Kafka + Kubernetes HPA = horizontal scale on demand.
- Postgres per service + read replicas + partitioning covers years of growth before exotic sharding.
- Go services isolate the latency-sensitive real-time paths from the bulk of business logic.
- GraphQL BFF keeps 3 clients fast and consistent without N bespoke endpoints.

See [06 — Scaling Strategy](06-scaling-strategy.md) for how each layer scales.
