# 04 — Data Model

Each service owns its schema (no shared DB). Below are the core entities and the few fields that matter most for a **fresh-veg, variable-weight, perishable** domain. IDs are UUIDs; timestamps (`created_at`, `updated_at`) are implicit.

## Identity & Auth
- **User**(id, phone, email?, name, role[customer|picker|rider|admin], status)
- **Address**(id, user_id, label, geo_point[lat,lng], line1, area, pincode, is_default)
- **Session/Token**(id, user_id, device, refresh_token_hash, expires_at)

## Catalog & Search
- **Category**(id, name, parent_id?, sort_order, image_url)
- **Product/SKU**(id, name, category_id, description, images[], **unit_type**[kg|g|piece|bunch], **base_unit_qty**, **is_variable_weight**, grade[A|B|economy], shelf_life_days, tags[])
- **ZoneProduct**(id, sku_id, zone_id, is_listed) — controls per-zone availability
- Search index (Elasticsearch): denormalized SKU + zone availability + current price.

## Pricing & Promotions
- **PriceRule**(id, sku_id, zone_id, **price_per_unit**, mrp, effective_from, effective_to)
- **Coupon**(id, code, type[flat|pct], value, min_order_value, max_discount, usage_limits, valid_zones[])
- **DeliveryFeeRule**(id, zone_id, slot_type, base_fee, free_above_value, surge_multiplier)

## Inventory & Stock (per dark store — freshness-critical)
- **DarkStore**(id, name, zone_id, geo_point, service_radius_km, capacity, status)
- **Batch/Lot**(id, sku_id, dark_store_id, procurement_id, **harvest_date**, **expiry_date**, grade, qty_received, qty_available, unit_cost)
- **StockLevel**(id, sku_id, dark_store_id, qty_available, qty_reserved, reorder_point) — aggregate view
- **StockReservation**(id, order_id, sku_id, dark_store_id, batch_id, reserved_qty, status, expires_at)
- **Wastage**(id, batch_id, qty, reason[spoilage|damage|expiry], recorded_by)
- **FEFO rule:** picking selects the batch with the **earliest expiry_date** first.

## Cart & Checkout
- **Cart**(id, user_id, zone_id, status) 
- **CartItem**(id, cart_id, sku_id, requested_qty, estimated_unit_price, estimated_line_total)
- **CheckoutDraft**(id, cart_id, address_id, slot_id, payment_method, **estimated_total**, **preauth_buffer_pct**)

## Order Management (the orchestrator)
- **Order**(id, user_id, dark_store_id, zone_id, slot_id, status[state machine], payment_id, **estimated_total**, **final_total**, delivery_fee, discount, address_snapshot, placed_at)
- **OrderItem**(id, order_id, sku_id, requested_qty, **packed_qty**, unit_price, **final_line_total**, substitution_of_sku_id?, status[pending|picked|substituted|out_of_stock])
- **OrderEvent**(id, order_id, type, payload, occurred_at) — audit/event-sourced trail
- **WeightReconciliation**(id, order_id, estimated_total, final_total, delta, action[capture|refund])

## Fulfillment (Picking)
- **PickTask**(id, order_id, dark_store_id, picker_id, status, started_at, completed_at)
- **PickLine**(id, pick_task_id, order_item_id, batch_id, **weighed_qty**, substitution_sku_id?, note)

## Logistics & Delivery
- **Zone**(id, name, city, **service_polygon**(PostGIS geometry), status) — 20 km serviceability
- **DeliverySlot**(id, dark_store_id, date, start_time, end_time, capacity, booked_count, type[express|scheduled])
- **Rider**(id, user_id, vehicle_type, current_geo_point, status[available|on_trip|offline], rating)
- **Trip**(id, rider_id, status, started_at, ended_at) — a trip may batch multiple deliveries
- **Delivery**(id, order_id, trip_id, rider_id, eta, delivered_at, proof_url, otp)
- **RiderLocationPing**(rider_id, geo_point, ts) — time-series, streamed via WS, TTL'd/rolled to analytics

## Payments & Wallet
- **Payment**(id, order_id, gateway, method[upi|card|netbanking|cod|wallet], **preauth_amount**, **captured_amount**, status)
- **Refund**(id, payment_id, amount, reason, status)
- **Wallet**(id, user_id, balance), **WalletTxn**(id, wallet_id, amount, type, ref)

## Procurement & Supplier
- **Supplier**(id, name, type[farmer|mandi|wholesaler], contact, geo_point, rating)
- **PurchaseOrder**(id, supplier_id, dark_store_id, status, expected_date, total_cost)
- **POItem**(id, po_id, sku_id, qty, agreed_unit_cost, grade)
- **GRN** (Goods Receipt Note)(id, po_id, received_at, qc_status) → creates **Batch/Lot** records.

## Key Modeling Decisions

1. **Variable weight is first-class:** `requested_qty` vs `packed_qty` vs `final_line_total` are separate fields; `WeightReconciliation` records the money delta explicitly.
2. **Batch/Lot enables FEFO + traceability:** every packed item links to a batch → supplier → farm/mandi.
3. **Everything zone/dark-store scoped:** `zone_id` / `dark_store_id` on catalog listing, pricing, inventory, slots, orders — the backbone of multi-zone scaling.
4. **Event trail (`OrderEvent`)** gives an auditable, replayable history for support and analytics.
5. **Geo via PostGIS** for polygons/serviceability + **Redis Geo** for fast rider proximity.

See [05 — Logistics](05-logistics-and-delivery.md) for how zones, slots, and dispatch use these entities.
