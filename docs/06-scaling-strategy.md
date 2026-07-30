# 06 — Scaling Strategy & Non-Functional Requirements

Designed so growth = **add zones/dark stores + scale pods**, never a re-architecture.

## Scaling Dimensions

| Growth vector | How we scale |
|---------------|--------------|
| **More customers/traffic** | Stateless services + Kubernetes HPA (autoscale on CPU/RPS/lag); read replicas; Redis + CDN caching. |
| **More geography** (new zone → new city) | Everything is zone/dark-store scoped. New area = create Zone polygon + DarkStore + list catalog + assign riders. Config, not code. |
| **More dark stores** | Each store is an independent inventory + slot unit; dispatch/selection already multi-store aware. |
| **More SKUs/catalog** | Elasticsearch scales horizontally; catalog service read-heavy + cached. |
| **More orders/writes** | Partition/shard hot tables (orders by zone+date, location pings time-series); Kafka partitions by zone/order key. |
| **Analytics volume** | Offload from OLTP to ClickHouse/warehouse via CDC/streaming; never report off the transactional DB. |

## Multi-Zone / Multi-City Blueprint

1. **Zone as the unit of expansion:** polygon + dark store(s) + catalog listing + pricing + rider fleet + slots.
2. **Tenant-free but zone-partitioned:** one platform, data partitioned by zone_id — cheaper and simpler than per-city deployments, and enables cross-zone analytics.
3. **City = a cluster of zones** with a shared config profile (language, payment prefs, tax rules).
4. **Regional infra later:** if expanding far beyond AP, add cloud regions; the region-portable IaC (Terraform) makes this a rollout, not a rebuild.

## Non-Functional Requirements (targets)

| Attribute | Target |
|-----------|--------|
| **Availability** | 99.9% for customer-facing APIs; graceful degradation (e.g., search down → cached catalog). |
| **Latency** | Catalog/search p95 < 300 ms; add-to-cart p95 < 200 ms; serviceability check < 150 ms; live-tracking update < 2 s. |
| **Order integrity** | No double-charge / no lost orders — idempotency keys, transactional outbox, saga compensations. |
| **Scalability** | Handle 10x peak (festival/morning rush) via autoscale + slot capacity gating. |
| **Consistency** | Strong for payments/stock reservation; eventual (seconds) for search/analytics is fine. |
| **Security** | TLS everywhere; PCI scope isolated (tokenized payments via Razorpay — no raw card data stored); OWASP hardening; least-privilege IAM; PII encryption at rest. |
| **Data durability** | Multi-AZ Postgres with PITR backups; Kafka replication factor ≥ 3. |
| **Observability** | Full traces/metrics/logs; business + system dashboards; alerting with on-call. |

## Reliability Patterns

- **Circuit breakers & timeouts** on all inter-service calls.
- **Bulkheads:** isolate the payment and dispatch paths so a slow analytics/notification path can't take them down.
- **Graceful degradation:** if a non-critical dependency fails (recommendations, reviews), the order path still completes.
- **DR:** multi-AZ by default; documented RTO/RPO; regular restore drills.

## Performance Levers (cheap wins first)

1. Cache catalog, prices, and serviceability results in Redis/CDN (high read:write ratio).
2. Precompute per-zone catalog snapshots; invalidate on price/stock events.
3. Connection pooling + query indexing (esp. PostGIS GiST, order lookups).
4. Async-ify anything not on the critical path (notifications, analytics, invoicing).

## Cost Awareness

- Start on a **small managed EKS cluster + managed Postgres/Redis**; scale up, not out prematurely.
- Autoscale down off-peak (veg demand is spiky: morning/evening) to save cost.
- Use spot instances for stateless workers and batch jobs.
- Revisit self-managed Kafka vs. managed (MSK) as volume grows — start managed for lower ops burden.

See [07 — Roadmap](07-roadmap-and-phases.md) for the build sequence.
