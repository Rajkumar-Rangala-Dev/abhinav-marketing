# Handover

What you are receiving, how to run the shop day to day, and what still needs
doing before the first real customer.

Two audiences: the first half is for whoever runs the shop, the second for
whoever maintains the software. No overlap needed — the shop owner should never
have to read code or open a terminal.

---

# Part 1 — Running the shop

Everything is done from **`/admin`**. Sign in with the admin account and nothing
below needs a developer or a redeploy.

## Your day

| When | What | Where |
| --- | --- | --- |
| Morning | See new orders, today's revenue, what is running low | `/admin` |
| As orders arrive | Accept them, or decline with a reason | `/admin/orders` |
| Before the van leaves | Print a packing slip per order | Order detail → **Packing slip** |
| On the round | Mark **Out for delivery**, then **Delivered** | `/admin/orders` |
| Evening | Update stock for tomorrow | `/admin/products` |
| Weekly | Sales report, export to CSV for your accountant | `/admin/reports` |

## Working an order

An order moves through fixed stages, and the customer sees each one on their
tracking page along with an email:

```
Order placed → Accepted → Packed → Out for delivery → Delivered
```

You cannot skip a stage or go backwards — that is deliberate, so the customer's
timeline is always truthful. Two exits from the happy path:

- **Decline order** — before you accept. Stock goes straight back on sale.
- **Delivery failed** — nobody was home. Call the customer and rearrange.

Cash-on-delivery orders are marked paid automatically when you mark them
delivered.

## Changing prices, stock and products

- **`/admin/products`** — add a product, change a price, edit a description,
  upload a photo, set stock. Stock is editable inline on the list, which is the
  fast way to do a whole morning's update.
- Each product has **pack sizes** with their own price, stock and photo. A
  customer picks the pack size on the product page.
- To stop selling something, use the **visibility toggle** rather than deleting
  it. Anything that appears on a past order cannot be deleted, so your order
  history stays accurate.

## Changing how the shop works

**`/admin/settings`**, and every change takes effect on the next page load. No
developer needed for any of this:

| Setting | What it does |
| --- | --- |
| Delivery fee tiers | What you charge by distance |
| Minimum order | Below this, customers cannot check out |
| Free delivery above | Set blank to switch free delivery off |
| Delivery radius | How far you will go, in km |
| Delivery slots | The time windows customers can pick |
| Order cutoff | Order after this and it moves to the next day |
| Cash on delivery | On or off |
| Online payment | On or off — currently **off** |
| Open / Close store | Stops checkout with a message you write |

The storefront reads these, so the delivery-area page, the home page and checkout
all stay consistent with what you actually charge. Change a fee tier and the
website updates itself.

### Closing for a day

Use **Close store** for a festival or a day off. Customers can still browse, but
checkout is blocked with your message. Orders already in progress are unaffected.

## When something goes wrong

| Problem | What to do |
| --- | --- |
| Customer says they never got a confirmation email | Check the order exists in `/admin/orders`. Ask them to check spam. |
| You accepted an order by mistake | Call the customer, then use **Cancel order** while it is still with you |
| An item is out of stock after you accepted | Call the customer, then refund that item or cancel the order |
| A customer wants to change their address | Cancel and ask them to reorder. Addresses are fixed once an order is placed. |
| The website looks broken | Contact whoever maintains it; see Part 2 |

---

# Part 2 — For the developer

## What this is

| Piece | Stack |
| --- | --- |
| API | Python 3.12, FastAPI, SQLAlchemy, Alembic, PostgreSQL 16 |
| Web | TypeScript, Next.js 15 App Router, Tailwind |
| Auth | Email and password, Argon2 hashes, JWT access + rotating refresh, httpOnly cookies |
| Payments | Razorpay, currently switched off in store settings |
| Images | Cloudinary, uploaded direct from the browser with a signed request |
| Email | SMTP, Jinja2 templates |

The API is the single backend for the web app and any future Android client.
`GET /openapi.json` describes all of it, and `npm run gen:api` regenerates the
TypeScript client from that document.

## Getting it running

```bash
docker compose up -d                 # Postgres on 5433, MailHog on 8025

cd api
python -m venv .venv && .venv\Scripts\pip install -e ".[dev]"
copy .env.example .env               # then fill it in
.venv\Scripts\python -m alembic upgrade head
.venv\Scripts\python -m app.seed     # catalogue + admin account
.venv\Scripts\python -m uvicorn app.main:app --port 8000

cd ..\web
npm ci
copy .env.example .env.local         # then fill it in
npm run dev
```

MailHog at <http://localhost:8025> catches every email in development, so you can
watch the order emails without sending anything real.

## Tests

```bash
cd api  && .venv\Scripts\python -m pytest        # 605 tests
cd api  && .venv\Scripts\python -m ruff check app tests
cd api  && .venv\Scripts\python -m alembic check # migrations match the models
cd web  && npm run typecheck
cd web  && npm run test:run                      # 67 unit tests
cd web  && npm run e2e                           # 8 browser journeys
```

`npm run e2e` drives a real browser and **writes real data** — accounts and
orders are created and left behind. Point it at a disposable database, never at
production. `python -m app.reset --yes` clears up afterwards.

CI runs everything except the E2E suite on every push
(`.github/workflows/ci.yml`).

## Clearing test data

```bash
python -m app.reset                      # report only, changes nothing
python -m app.reset --yes --reset-stock  # delete and restore seeded stock
```

Removes orders, customers, carts, addresses, sessions and logs. Keeps the
catalogue, the store settings and admin accounts, and restarts the id sequences
so the next order is numbered from 1. Refuses to run against
`ENVIRONMENT=production` without an explicit extra flag.

## The scheduled job that is not optional

```bash
python -m app.jobs.expire_pending_payments
```

Run every 10–15 minutes. Stock is decremented when an order is created, before
payment, so a customer cannot lose their basket mid-payment. Every abandoned
online checkout therefore holds stock until this releases it. Without it, items
silently go out of stock and stay there.

On a paid Render plan it is the cron service in `render.yaml`. On the free tier
it is `.github/workflows/expire-pending-payments.yml`. It matters only once
online payment is switched on, but wire it up anyway so it is not forgotten.

## Things that will bite you

Learned the hard way; each one cost real time.

- **`settings.cors_origins` is a string, not a list.** pydantic-settings
  JSON-decodes list fields. Use `settings.cors_origin_list`.
- **`CORS_ORIGINS` must match the web domain exactly**, scheme included. Getting
  it wrong gives you a deployment that builds cleanly and then fails every
  request in the browser. This is the single most common deployment failure.
- **`NEXT_PUBLIC_*` values are inlined at build time**, not read at runtime.
  Changing one needs a rebuild, not a restart.
- **Never rebuild while `next start` is running.** It serves a build you have
  just overwritten and starts returning 404s on pages that exist.
- **`str(URL)` masks the database password.** Use
  `url.render_as_string(hide_password=False)`.
- **Money is integer paise everywhere.** Never introduce a float. Razorpay works
  in paise too.
- **Migrations are not in the container `CMD`** on purpose. Run
  `alembic upgrade head` as a release step, or replicas race each other.
- **Store settings live in the database, not in environment variables.** Fee
  tiers, minimums and the cutoff are all editable by the shop owner. Do not
  hard-code them into a page.

## Deployment

- [`DEPLOY-FREE.md`](DEPLOY-FREE.md) — zero-cost hosting, with an honest account
  of what free costs you
- [`DEPLOYMENT.md`](DEPLOYMENT.md) — production runbook, backups, security
  checklist, troubleshooting

---

# Part 3 — Before the first real customer

Nothing here needs code. All of it needs you.

## Must do

- [ ] **Change the admin password.** It is currently the seeded default and is
      written down in the setup docs. Change it, then remove
      `SEED_ADMIN_PASSWORD` from the environment.
- [ ] **Real contact details** in `/admin/settings` — phone, email, address. They
      are placeholders (`+91 90000 00000`) and appear on the contact page, in the
      footer and in every email.
- [ ] **Real product photos.** The catalogue ships with five placeholder drawings
      covering nineteen products. Upload real ones from `/admin/products`.
- [ ] **Check the catalogue.** Nineteen products and thirty-six pack sizes are
      seeded as a realistic starting point. Prices and stock are examples, not
      the client's actual numbers.
- [ ] **Set the store's own coordinates** in `/admin/settings` if the shop is not
      at the seeded Visakhapatnam location. Delivery distance is measured from
      there, so a wrong position misprices every order.
- [ ] **Verify the delivery fee tiers and minimum order** are what the client
      actually wants to charge.

## Should do

- [ ] A domain, and HTTPS on it
- [ ] Verify the email sending domain (SPF and DKIM), or confirmations land in spam
- [ ] Take one database backup and restore it once, so the client is not
      inheriting an untested claim. Procedure is in `DEPLOYMENT.md`.
- [ ] Walk the whole customer journey on the live site once, end to end

## Only when the client wants online payments

Currently cash on delivery only, which is a setting rather than a limitation.

- [ ] Razorpay KYC and activation. They review the live website first, so the
      site must be deployed and the contact details real.
- [ ] Set `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` on
      the API, and `NEXT_PUBLIC_RAZORPAY_KEY_ID` on the web app — the last one
      needs a rebuild
- [ ] Add the webhook: `POST /api/v1/webhooks/razorpay`, events
      `payment.captured`, `payment.failed`, `order.paid`, `refund.processed`,
      `refund.failed`
- [ ] Turn **Online payment** on in `/admin/settings`
- [ ] Place one real order and refund it. The integration is tested against
      Razorpay's test mode and works, but no live rupee has moved through it.
- [ ] Wire up `expire_pending_payments` on a schedule before taking the first
      prepaid order

## Known gaps

Stated plainly so nobody discovers them later:

- **Live payments are unproven.** Test mode verified, live never exercised.
- **No accessibility audit.** The build follows sound practice — keyboard
  navigation, focus rings, reduced-motion support, ARIA labelling — but axe has
  not been run over it.
- **No delivery-partner role.** Two roles only: customer and admin. Delivery
  staff do not log in; the shop marks orders on their behalf. This was a
  deliberate choice, not an oversight.
- **Tracking is a status timeline, not live GPS.** Also deliberate.
- **Product search is database text matching**, not fuzzy. It handles
  "mushroom" and "milk" well; it will not correct a typo.
