# 07 — Roadmap & Phases

A build sequence that gets a **real, revenue-generating MVP live in Vizag fast**, then hardens and scales. Timelines assume a small focused team (see below); treat them as relative effort, not commitments.

## Guiding sequencing rules
- Ship the **narrowest end-to-end flow** first (order → pick → deliver → pay) in **one dark store, one zone**.
- Don't build ML/optimization until you have data and volume to justify it.
- Manual/ops-assisted before automated (e.g., manual rider assignment before dispatch optimization).

---

## Phase 0 — Foundations (Weeks 0–4)
**Goal:** repo, infra, and skeleton so features have a home.
- Monorepo + CI/CD (GitHub Actions), Terraform for AWS (ap-south-1), EKS + managed Postgres/Redis.
- API gateway + Identity/Auth (OTP login, roles).
- Shared design system (Figma → Flutter + web components), observability baseline (logs/metrics/traces, Sentry).
- **Exit:** a user can sign up/log in on all 3 clients; pipelines deploy to staging.

## Phase 1 — MVP: one zone, one dark store (Weeks 4–14)
**Goal:** take a real order to a real door and get paid.
- **Catalog & Search** (curated SKUs, variable-weight, per-zone availability) + **Pricing** (per-kg rules, delivery fee, MOV).
- **Serviceability** (PostGIS 20 km polygon) + address management.
- **Cart & Checkout** with variable-weight estimate + **pre-auth buffer**.
- **Payments** (Razorpay: UPI/cards + COD) with pre-auth → capture.
- **Order Management** state machine + **Inventory** (stock, reservation, FEFO batches).
- **Picker app** (pick, weigh, substitute, pack) → **Weight reconciliation** (capture/refund delta).
- **Rider app** (manual/greedy assignment) + **live tracking** (WebSocket) + POD.
- **Admin console** (catalog, pricing, inventory, orders, basic ops).
- **Notifications** (order status push/SMS).
- **Exit:** end-to-end order fulfilled in one Vizag sub-zone; unit economics visible.

## Phase 2 — Harden & delight (Weeks 14–22)
**Goal:** reliability + UX that retains customers.
- **Scheduled delivery slots** + capacity gating; express window SLAs.
- **Procurement module** (suppliers, POs, GRN → batches) + wastage tracking.
- **Substitution UX** (customer approve/deny), ratings & reviews, reorder, order history.
- Coupons/promotions; wallet + refunds polish.
- Reliability: idempotency/outbox everywhere, circuit breakers, load test (k6), DR drill.
- Analytics dashboards (fill rate, on-time %, wastage, slot utilization).
- **Exit:** stable ops, repeat-purchase loop working, data to guide expansion.

## Phase 3 — Scale within Vizag (Weeks 22–34)
**Goal:** cover the full 20 km well and profitably.
- **Add dark stores** to shrink delivery radius/time; multi-store order selection + split orders.
- **Rider batching** (multiple drops per trip); improved ETA.
- **Dispatch v2** (cost-function assignment in Go).
- Demand-based **slot capacity** tuning; inbound/procurement automation (reorder points).
- Performance: caching layers, read replicas, partition hot tables.
- **Exit:** whole 20 km served with strong on-time % and healthy delivery cost.

## Phase 4 — Growth & intelligence (Weeks 34+)
**Goal:** expand and get smart.
- **New zones → new city** (config-driven expansion using zone blueprint).
- **ML demand forecasting** (reduce wastage, optimize procurement) & **dynamic pricing**.
- **Subscriptions** (daily/weekly veg baskets — great fit for fresh produce), loyalty.
- Route optimization, B2B/bulk orders, possible 3rd-party seller marketplace.
- Advanced personalization & recommendations.

---

## Suggested Team (lean MVP)
- 1 Product/Ops lead (also runs the first dark store).
- 2 Backend (Node/NestJS; 1 with Go for geo/dispatch).
- 2 Mobile (Flutter — customer + rider/picker).
- 1 Web/Admin (Next.js).
- 1 Designer (UX + design system).
- 1 DevOps/Platform (part-time initially).
- Grows with phases; procurement/ops staff scale with dark stores.

## Biggest Risks & Mitigations
| Risk | Mitigation |
|------|------------|
| Wastage kills margins | FEFO, slot-batched procurement, demand data early, start narrow catalog. |
| Variable-weight billing disputes | Transparent final bill, pre-auth+capture, easy photo refunds. |
| Delivery too slow → veg not "fresh" | Dark-store density over radius; batching; slot planning. |
| Over-engineering before traction | Phase 0–1 ships thin; add microservice granularity/ML only when data demands. |
| Supply reliability (farmers/mandis) | Multiple suppliers per SKU, grade flexibility, substitution flow. |

## Definition of MVP success
A Vizag customer orders fresh veg on iOS/Android/Web, picks a slot or express, pays by UPI, watches the rider on a map, receives fresh produce billed to actual weight — and reorders next week. Everything else scales from there.
