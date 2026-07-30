# 01 — Product & Scope

## Vision

Deliver farm-fresh vegetables to homes and businesses across Visakhapatnam, faster and fresher than the local market, with transparent pricing and reliable quality. Start hyperlocal (20 km radius), expand zone by zone, then city by city.

## Why "fresh vegetables" is NOT the same as Swiggy/Zomato

This distinction drives most backend decisions. Restaurant delivery is a **marketplace of third-party kitchens**; we are an **inventory-owning grocer**.

| Dimension | Restaurant delivery (Swiggy/Zomato) | Fresh veg (this app — like Blinkit/BigBasket) |
|-----------|-------------------------------------|-----------------------------------------------|
| Who holds stock | Restaurants | **We do** (dark stores) |
| Catalog | Menus per restaurant | Single curated SKU catalog per zone |
| Pricing | Fixed menu price | **Per-kg / per-unit, variable weight** |
| Order accuracy | Made-to-order | **Pick, weigh, substitute** if short |
| Shelf life | Cooked fresh | **Perishable — FEFO, wastage, grading** |
| Sourcing | N/A (restaurant's job) | **Procurement from farmers/mandis/Rythu Bazaar** |
| Fulfillment | Restaurant → rider | **Dark store: pick → pack → weigh → dispatch** |
| Delivery timing | ASAP | **Express + scheduled slots** |

**What we borrow from Swiggy/Zomato:** the *engineering* — microservices, real-time GPS tracking, rider dispatch/allocation algorithms, surge/ETA logic, notification systems, and polished UX.

## Personas & Apps

1. **Customer** (iOS / Android / Web): browse catalog, see live prices & availability, order for express or a slot, track rider live, rate & reorder.
2. **Picker / Store Ops** (tablet/PWA in dark store): receive orders, pick items, weigh variable items, mark substitutions, hand off to rider, manage inbound stock & wastage.
3. **Rider / Delivery Partner** (Android app): accept trips, navigate, batch deliveries, capture proof-of-delivery, cash/UPI collection.
4. **Admin / Ops Console** (Web): catalog & pricing, inventory, procurement, zones & dark stores, promotions, analytics, customer support.
5. **Procurement / Category Manager** (Web): source produce, manage suppliers, purchase orders, quality grading, cost & margin.

## Core Customer Journey

Browse → Add to cart (see variable-weight estimate) → Choose slot/express → Pay (UPI/card/COD) → Store picks & weighs → **Final bill reconciled to actual weight** → Rider delivers → Rate → Reorder.

## Domain Concepts Unique to Fresh Veg

- **Variable weight & final billing:** "1 kg tomatoes" is an estimate. Actual packed weight (e.g., 0.97 kg) sets the final charge. Pre-authorize a buffer (e.g., +10%) and settle to actual — a first-class backend feature, not an afterthought.
- **FEFO (First-Expiry-First-Out):** inventory picked by earliest expiry/harvest date to minimize wastage.
- **Quality grading:** SKUs graded (A/B/economy); grade affects price and shelf life.
- **Substitutions:** if an item is short, offer a rule-based or customer-approved substitute (via app notification).
- **Batch/lot traceability:** every stock unit tied to a procurement batch → source farm/mandi, for recalls and freshness claims.
- **Wastage & shrinkage:** unsold/spoiled stock tracked; feeds demand forecasting and procurement.
- **Minimum order value + delivery fee logic** per zone and per slot.

## MVP Boundary (Phase 1)

**In:** Customer apps (iOS/Android/Web), 1–2 dark stores, curated catalog with variable-weight pricing, express + slot delivery, UPI/card/COD, live tracking, picker app, rider app, admin console (catalog/inventory/orders), 20 km geofence.

**Deferred:** Multi-city, ML demand forecasting, loyalty/subscriptions, advanced dynamic pricing, B2B/bulk, marketplace of 3rd-party sellers.

See [07 — Roadmap](07-roadmap-and-phases.md) for phasing.
