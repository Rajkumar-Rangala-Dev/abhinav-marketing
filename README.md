# FreshVeg Delivery Platform — Visakhapatnam

A quick-commerce platform for delivering **fresh vegetables** within a **20 km radius of Visakhapatnam**, available on **iOS, Android, and Web**. Built with a robust, dynamic, event-driven backend (inspired by Swiggy/Zomato/Blinkit) and a best-in-class UI/UX, designed from day one to scale to new zones and cities.

> **Important framing:** Fresh vegetable delivery is **q-commerce / grocery**, not restaurant food delivery. We own the inventory. This changes everything about the backend: variable-weight pricing, perishability (FEFO), dark-store fulfillment, substitutions, and procurement from farmers/mandis. We borrow Swiggy/Zomato's *engineering patterns* (microservices, real-time tracking, dispatch), but the *domain model* is closer to Blinkit/Zepto/BigBasket.

---

## Documentation Index

| Doc | What's inside |
|-----|---------------|
| [01 — Product & Scope](docs/01-product-and-scope.md) | Vision, personas, domain model, why veg ≠ restaurant, MVP boundary |
| [02 — System Architecture](docs/02-system-architecture.md) | Microservices, event-driven design, order lifecycle, real-time tracking |
| [03 — Tech Stack](docs/03-tech-stack.md) | Backend, web, iOS, Android, infra, DevOps, and the rationale for each |
| [04 — Data Model](docs/04-data-model.md) | Core entities, per-service databases, variable-weight & inventory design |
| [05 — Logistics & Delivery](docs/05-logistics-and-delivery.md) | 20 km geofencing, dark-store placement, slotting, rider dispatch |
| [06 — Scaling Strategy](docs/06-scaling-strategy.md) | NFRs, multi-zone/multi-city, performance, reliability, cost |
| [07 — Roadmap & Phases](docs/07-roadmap-and-phases.md) | Phased delivery plan, MVP → scale, team & rough timeline |

---

## The 60-Second Summary

- **Model:** Own-inventory dark stores (micro-fulfillment centers) placed across Vizag so any point in the 20 km zone is within a short rider trip.
- **Fulfillment:** Customer orders → nearest dark store with stock is chosen → picker packs (weighs variable items) → rider delivers in a scheduled slot or express window.
- **Backend:** Polyglot microservices behind an API gateway, communicating via a Kafka event bus. Real-time order/rider tracking over WebSockets. PostgreSQL + PostGIS for transactional/geo data, Redis for hot state, Elasticsearch for catalog search.
- **Apps:** Native or React Native/Flutter for iOS & Android; Next.js for web. Shared design system for consistent UX.
- **Freshness-first domain:** FEFO inventory, quality grading, batch/lot traceability to source farm/mandi, weight reconciliation at packing, and smart substitutions.
- **Scale-ready:** Everything is zone-scoped and stateless where possible, so onboarding a new zone or city is configuration + a new dark store, not a rewrite.

See [docs/07-roadmap-and-phases.md](docs/07-roadmap-and-phases.md) for how we'd actually build this, phase by phase.
