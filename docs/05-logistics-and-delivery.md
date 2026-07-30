# 05 — Logistics & Delivery

This is where fresh-veg q-commerce wins or loses: getting the right produce, fresh, to the door, on time, profitably. Target: **20 km radius across Visakhapatnam**.

## 1. Serviceability & Geofencing (the 20 km zone)

- Model Vizag as one or more **Zones**, each with a **PostGIS service polygon** (not just a naive 20 km circle — exclude water/non-serviceable areas like parts of the coast/hills).
- **Serviceability check** on app open / address entry: `ST_Contains(zone_polygon, customer_point)`. Fast, indexed (GiST).
- Return: serviceable? → which zone → which dark store(s) → available slots + ETA.
- Out-of-zone users see a "notify me when we launch here" capture (fuels expansion decisions).

## 2. Dark Store Placement (micro-fulfillment)

Instead of one warehouse trying to cover 20 km (too slow, produce degrades), place **multiple dark stores** so most customers are within a short (3–6 km) rider trip.

- **Phase-1 suggestion:** 1–2 dark stores in high-density Vizag areas (e.g., near MVP Colony / Gajuwaka / Madhurawada corridors — validate with demand data), each covering a sub-zone.
- Each **DarkStore** has its own inventory, catalog availability, pricing overrides, and slot capacity.
- **Dark-store selection** for an order: nearest store (by road distance / drive-time, not straight line) that has **all items in stock**; else split-order or substitution logic.
- As density grows, add stores to shrink delivery radius and time — a pure scaling lever.

## 3. Delivery Modes & Slotting

- **Express:** deliver within a target window (e.g., 30–60 min) from the nearest store. Capacity-gated by available riders + picker throughput.
- **Scheduled slots:** fixed windows (e.g., 7–9 AM, 6–8 PM). Great for fresh veg — customers plan daily/weekly, and it lets ops **batch procurement and picking**.
- **DeliverySlot** has a **capacity** and **booked_count**; checkout only offers slots with headroom. This prevents overload and protects on-time %.
- Slot capacity is a config lever per dark store — tune per demand without code changes.

## 4. Rider Dispatch & Allocation

The latency-sensitive core — implement in **Go**, back it with **Redis Geo** + Kafka.

- **Rider tracking:** rider app streams GPS pings → Redis Geo (`GEOADD`) for live proximity, and to Kafka → analytics.
- **Assignment algorithm (v1, greedy):** when an order is `PACKED`, find nearest `available` rider to the dark store within a radius, factoring current load and rating. Assign, emit `RiderAssigned`.
- **Batching:** group multiple orders from the same store heading to nearby drop points into one **Trip** (big efficiency win at density). Constrain by freshness (don't let veg sit) and detour limits.
- **ETA:** distance/drive-time via Maps API + historical store handling time; recompute as rider moves.
- **v2 (scale):** optimization-based assignment (cost function over distance, load balance, slot deadlines, batching) — evolve from greedy once volume justifies it.

## 5. Live Tracking (customer experience)

- Customer app subscribes over **WebSocket**; `Delivery Tracking` service streams rider location + status (`PACKED → OUT_FOR_DELIVERY → NEARBY → DELIVERED`).
- Map shows rider marker, ETA, route line — the Swiggy/Zomato-grade experience.
- **Proof of delivery:** OTP or photo; stored to S3, linked on the order.

## 6. Freshness & Quality in the Flow

- **FEFO picking:** pick list orders batches by earliest expiry; picker scans batch to confirm.
- **Quality gate at packing:** picker can flag/replace a sub-par item → triggers substitution flow.
- **Cold handling:** insulated bags for leafy greens; short trip times (via dark-store density) are the real freshness protector.
- **Substitution UX:** if short, app notifies customer with a suggested swap (approve/deny within a time window) — protects fill rate and trust.

## 7. Reverse Logistics

- **Returns/refunds** for damaged/spoiled items: photo-based claim → instant refund/wallet credit per policy → item flagged as `Wastage`, feeding quality analytics on suppliers/batches.

## 8. Key Operational Metrics (drive dashboards & alerts)

- **On-time delivery %**, average delivery time, express vs slot mix.
- **Fill rate** (ordered vs delivered qty), substitution rate, out-of-stock rate.
- **Wastage %** per SKU/batch/supplier, inventory turnover.
- **Rider utilization**, orders per trip (batching efficiency), cost per delivery.
- **Slot utilization** per dark store (capacity planning input).

See [06 — Scaling Strategy](06-scaling-strategy.md) for how zones/dark stores multiply as we grow.
