# Abhinav Marketing

Online ordering and delivery for **Abhinav Marketing**, a fresh produce and dairy business in
Visakhapatnam. Customers order mushrooms, corn, milk, curd, paneer and ghee; the shop accepts and
fulfils orders from an admin console. Delivery is limited to a 20 km radius around the store.

- **API** — Python 3.10+, FastAPI, PostgreSQL, SQLAlchemy 2, Alembic
- **Web** — Next.js 15 (App Router), TypeScript, Tailwind CSS
- **Payments** — Razorpay (UPI / cards / netbanking) and cash on delivery
- **Serviceability** — Google Maps geocoding plus a haversine distance check
- **Android later** — the API is the single backend; a future Expo app consumes the same endpoints

## Repository layout

```
abhinav-marketing/
├─ api/                 FastAPI service (the only backend, shared by web and mobile)
│  ├─ app/
│  │  ├─ core/          config, database, security, logging, error handling
│  │  ├─ models/        SQLAlchemy ORM and the order state machine
│  │  ├─ schemas/       Pydantic request/response models
│  │  ├─ routers/       HTTP endpoints, grouped by feature
│  │  ├─ services/      business logic (pricing, stock, orders, payments, email)
│  │  └─ seed.py        idempotent seed data
│  ├─ alembic/          database migrations
│  └─ tests/            pytest suite
├─ web/                 Next.js storefront + admin console
│  ├─ src/app/          routes
│  ├─ src/components/   UI components
│  └─ src/lib/          API client, helpers, env
├─ docker-compose.yml   local PostgreSQL + MailHog
└─ .github/workflows/   CI
```

## Prerequisites

- Docker Desktop (for PostgreSQL and MailHog)
- Python 3.10 or newer
- Node.js 20 or newer

## Local setup

### 1. Start the infrastructure

```powershell
docker compose up -d
```

This gives you PostgreSQL on **localhost:5433** (port 5433 avoids clashing with any local
PostgreSQL install) and MailHog, which captures every outbound email at
<http://localhost:8025>.

### 2. API

```powershell
cd api
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env
# generate a real secret:
#   python -c "import secrets; print(secrets.token_urlsafe(48))"
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.seed --demo
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

- API docs: <http://localhost:8000/docs>
- Health: <http://localhost:8000/health>, readiness: <http://localhost:8000/ready>

Seeded logins (development only, change before going live):

| Role     | Email                          | Password      |
| -------- | ------------------------------ | ------------- |
| Admin    | `admin@abhinavmarketing.in`    | `Admin@12345` |
| Customer | `customer@example.com`         | `Customer@123`|

### 3. Web

```powershell
cd web
npm install
Copy-Item .env.example .env.local
npm run dev
```

Storefront: <http://localhost:3000>

## Common commands

### API

| Command | What it does |
| --- | --- |
| `python -m uvicorn app.main:app --reload` | Run the API with autoreload |
| `python -m pytest` | Run the test suite |
| `python -m pytest --cov=app` | Tests with a coverage report |
| `python -m ruff check app tests` | Lint |
| `python -m ruff check --fix app tests` | Lint and autofix |
| `python -m alembic revision --autogenerate -m "..."` | Create a migration from model changes |
| `python -m alembic upgrade head` | Apply migrations |
| `python -m alembic downgrade -1` | Roll back one migration |
| `python -m app.seed --demo` | Re-seed (idempotent) |

Tests run against a separate `abhinav_marketing_test` database, created automatically on first
run. Each test executes inside a transaction that is rolled back, so tests never leak state.

### Web

| Command | What it does |
| --- | --- |
| `npm run dev` | Development server |
| `npm run build` | Production build |
| `npm run lint` | ESLint |
| `npm run typecheck` | TypeScript, no emit |
| `npm run test` | Vitest in watch mode |
| `npm run test:run` | Vitest once |
| `npm run e2e` | Playwright end-to-end tests |
| `npm run gen:api` | Regenerate the typed API client from the running API's OpenAPI schema |

Run `npm run gen:api` whenever an API endpoint or schema changes; the API must be running.

## Configuration

Every setting is read from environment variables. Copy `api/.env.example` to `api/.env` and
`web/.env.example` to `web/.env.local`, then fill in what you have. The app runs without the
third-party keys: payments, geocoding, image upload and email each degrade to a clearly reported
error or a development fallback instead of crashing.

| Variable | Where | Needed for |
| --- | --- | --- |
| `DATABASE_URL` | api | PostgreSQL connection |
| `JWT_SECRET_KEY` | api | Signing access tokens. Must be a long random string in production |
| `RAZORPAY_KEY_ID` / `RAZORPAY_KEY_SECRET` | api | Online payments |
| `RAZORPAY_WEBHOOK_SECRET` | api | Verifying payment webhooks |
| `GOOGLE_MAPS_API_KEY` | api | Geocoding addresses for the 20 km radius check |
| `CLOUDINARY_*` | api | Product image uploads |
| `SMTP_*` / `EMAIL_FROM` | api | Order emails |
| `API_INTERNAL_URL` | web | Where the Next.js **server** reaches the API. Read at run time, so the API can move without a rebuild. The browser never calls the API directly; it goes via `/api/proxy/*` |
| `NEXT_PUBLIC_RAZORPAY_KEY_ID` | web | Opening Razorpay Checkout |

Business rules that the shop owner changes day to day are **not** environment variables. Minimum
order value, delivery fee tiers, free-delivery threshold, service radius, delivery slots, the
order cutoff time and the store open/closed switch all live in the `store_settings` table and are
editable from the admin console.

## Business rules (defaults)

- Minimum order: ₹200
- Delivery fee by distance: ₹20 up to 5 km, ₹40 for 5–10 km, ₹60 for 10–20 km
- Free delivery above ₹800
- Service radius: 20 km from the store, measured from its coordinates
- Delivery slots: morning 7–10 AM, evening 5–8 PM; orders cut off at 8 PM for next-day delivery
- Payment: Razorpay or cash on delivery
- Roles: customer and admin. The admin advances every order through its statuses

## Money

All monetary values are stored and transmitted as **integer paise**, never floats. Razorpay also
works in paise, so this avoids rounding errors across the cart, delivery fee and refund
calculations. Formatting for display happens at the edges: `format_inr` on the API,
`formatPaise` on the web.

## Order lifecycle

```
                              ┌─ rejected (refund if prepaid)
pending_payment ─► placed ─►──┤
   (Razorpay)      (COD or    └─ accepted ─► packed ─► out_for_delivery ─► delivered
                    paid)                                     │
                                                              └─► failed_delivery
```

Transitions are enforced on the server; an invalid jump returns `409 Conflict`. Every change
appends a row to `order_status_events`, which is what the customer sees as their tracking
timeline. Stock is decremented when the order is created and restored on rejection or
cancellation.

## Deployment

Start with [`docs/HANDOVER.md`](docs/HANDOVER.md) if you are taking this over: it
covers running the shop day to day, the developer setup, and what still needs doing
before the first real customer.

Three paths, in order of preference:

- [`docs/DEPLOY-CLOUDRUN.md`](docs/DEPLOY-CLOUDRUN.md) — **recommended for a live shop.**
  Both services as containers on Google Cloud Run (Mumbai) with Neon Postgres. Free at a
  local shop's traffic, no commercial-use restriction, and no one-minute cold start. Needs a
  card on file, and a calendar reminder to upgrade the billing account before day 90.
- [`docs/DEPLOY-FREE.md`](docs/DEPLOY-FREE.md) — no card anywhere (Render free + Vercel
  Hobby + Neon). Fine for showing people, but the API sleeps after 15 minutes idle and takes
  about a minute to wake, and Vercel's Hobby plan is non-commercial only.
- [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) — the general production runbook: backups,
  security checklist, Razorpay live setup, troubleshooting. Read alongside either of the above.

The production runbook covers managed PostgreSQL, Razorpay live keys and the webhook URL,
Cloudinary and email providers, backups and restore drills, a security checklist and the
day-to-day admin guide.

`api/Dockerfile` and `web/Dockerfile` both build non-root production images and run anywhere
Docker does; each has been built and smoke-tested. `render.yaml` is a Render blueprint that
creates the database, the API service and the stock-release cron job together.

One thing to know before building the web image: `NEXT_PUBLIC_*` values are inlined by
`next build`, so they are **build arguments**, not runtime environment variables. Setting them
on the running container has no effect, and the failure is invisible until the browser calls
the wrong API address.

### Scheduled jobs

| Job | Suggested schedule | What it does |
| --- | --- | --- |
| `python -m app.jobs.expire_pending_payments` | every 10-15 minutes | Cancels online orders abandoned at the payment step and returns their stock to sale |

This one is required, not optional: stock is reserved when an order is created so a customer
cannot lose their basket mid-payment, so abandoned checkouts must be swept up. Add
`--dry-run` to see what it would do without changing anything.

On a paid plan this runs as the cron service in `render.yaml`. On the free tier, Render cron
is not included, so `.github/workflows/expire-pending-payments.yml` runs it on GitHub's
scheduler instead. Both call the same module.
