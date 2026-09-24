# Deploying free

A zero-cost way to get Abhinav Marketing on the public internet, so you can show
it to people, test on a phone, and get Razorpay to review your policy pages.

This document is the free path and its compromises. Read "What free costs you"
before you decide to trade money for it — and note that **order emails do not
send on this stack at all**, which is covered in step 6.

For a real shop, read [`DEPLOY-LIGHTSAIL.md`](DEPLOY-LIGHTSAIL.md): one $5/month
box, working email, nothing that sleeps, and no commercial-use restriction.
[`DEPLOYMENT.md`](DEPLOYMENT.md) covers the platform-agnostic production
concerns.

## The stack

| Layer | Service | Free allowance |
| --- | --- | --- |
| Web (Next.js) | Vercel Hobby | Generous; no card required |
| API (FastAPI) | Render free web service | 750 instance-hours/month |
| Database | **Neon** | 0.5 GB, no expiry, no card required |
| Email | Brevo | 300 emails/day — **but see step 6: Render's free tier blocks SMTP, so no email actually sends** |
| Product images | Cloudinary | ~25 GB storage and bandwidth |
| Payments | Razorpay | No monthly fee, ~2% per transaction |

Total: ₹0 per month.

### Do not use Render's free Postgres

Render's free database has a fixed 1 GB and **expires 30 days after creation**,
with a 14-day grace period before the data is deleted. You would lose your
catalogue and your entire order history a month after launch.

Neon's free plan has no time limit. Its compute sleeps after 5 minutes idle and
wakes in well under a second, which you will not notice behind an API that itself
takes a minute to wake.

This is the one deviation from `render.yaml`, which wires up a Render database
because that is the right choice on a paid plan.

## 1. Push to GitHub

Nothing deploys from your laptop. The repository is initialised but has no
commit yet:

```bash
cd C:\Users\rajku\Desktop\abhinav-marketing
git add .
git commit -m "Abhinav Marketing: initial commit"
git remote add origin https://github.com/<you>/abhinav-marketing.git
git push -u origin main
```

Before pushing, confirm no secrets are going up. This must print nothing:

```bash
git ls-files | grep -E "\.env$|\.env\.local$"
```

A **private** repository is fine everywhere except one place: GitHub Actions
minutes are unlimited on public repos but capped at 2,000 minutes/month on
private ones. The scheduled job below uses roughly 1 minute per run, which at
every 15 minutes is about 2,900 minutes/month. On a private repo, either widen
the schedule to every 30 minutes or make the repo public.

## 2. Database on Neon

1. Sign up at <https://neon.com> and create a project in **AWS ap-south-1
   (Mumbai)** — the closest region to Visakhapatnam.
2. Copy the **pooled** connection string. It looks like:

   ```
   postgresql://user:pass@ep-xxx-pooler.ap-south-1.aws.neon.tech/neondb?sslmode=require
   ```

3. Change the scheme to `postgresql+psycopg://`, which is what SQLAlchemy needs:

   ```
   postgresql+psycopg://user:pass@ep-xxx-pooler.ap-south-1.aws.neon.tech/neondb?sslmode=require
   ```

Keep `?sslmode=require`. Neon refuses unencrypted connections, and dropping it
gives a connection error that reads like a wrong password.

## 3. API on Render

The quickest route is **New > Blueprint**, pointed at the repo: `render.yaml` is
configured for the free tier and Render will prompt for each secret. It creates
no database, because the Neon string from step 2 goes in `DATABASE_URL`.

To set it up by hand instead, choose **New > Web Service** and configure:

   - Runtime: **Docker**
   - Dockerfile path: `./api/Dockerfile`
   - Docker build context: `./api`
   - Region: **Singapore**
   - Instance type: **Free**
   - Health check path: `/health`
   - Docker command (see the note on migrations below):

     ```
     sh -c "alembic upgrade head && { python -m app.seed --only-if-empty || echo '[start] seed did not run; see the message above. Continuing.'; } && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --proxy-headers --forwarded-allow-ips='*'"
     ```

     Migrations are fatal deliberately — the wrong schema means a broken app.
     A failed seed is not: it is logged and startup continues, because with no
     shell on this tier an API that is up with an empty catalogue can still be
     inspected over HTTP, while one that refuses to boot cannot.

Then set the environment variables:

   | Variable | Value |
   | --- | --- |
   | `DATABASE_URL` | your Neon string from step 2 |
   | `JWT_SECRET_KEY` | `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
   | `ENVIRONMENT` | `production` |
   | `DEBUG` | `false` |
   | `WEB_CONCURRENCY` | `1` (the free instance has 512 MB) |
   | `CORS_ORIGINS` | your Vercel URL, filled in at step 5 |
   | `API_BASE_URL` | your Render URL, e.g. `https://abhinav-api.onrender.com` |
   | `WEB_BASE_URL` | your Vercel URL, filled in at step 5 |
   | `EMAIL_BACKEND` | `console` for now; SMTP at step 6 |

4. Deploy. The first Docker build takes about five minutes.

### Migrations and the first seed

The free plan has neither a pre-deploy hook **nor a shell** — Render's Shell is a
paid feature, so there is nowhere to type `alembic upgrade head`. Both therefore
run from the Docker command shown above, before uvicorn replaces the shell.

This is safe here only because a free service runs a single instance. With more
than one, they would race to migrate, which is why the production setup moves
this to `preDeployCommand` instead.

`--only-if-empty` is doing real work: it seeds the catalogue on the very first
boot and then does nothing, ever. The plain `python -m app.seed` re-applies every
price, name and description from `app/seed.py`, so running it on each restart
would silently revert whatever the shop owner edited in the admin console and
re-activate products they had hidden. Free services restart often, so this would
have been a slow and baffling bug.

Never pass `--demo` on anything public: it creates a customer account with a
password published in this repository.

Check it came up:

```bash
curl https://abhinav-api.onrender.com/health   # process alive
curl https://abhinav-api.onrender.com/ready    # database reachable too
```

## 4. Web on Vercel

1. At <https://vercel.com>, **Add New > Project**, select the repo.
2. Set **Root Directory** to `web`. Vercel detects Next.js; leave the rest alone.
3. Environment variables:

   | Variable | Value |
   | --- | --- |
   | `API_INTERNAL_URL` | `https://abhinav-api.onrender.com` |
   | `NEXT_PUBLIC_SITE_URL` | `https://<project>.vercel.app` |
   | `NEXT_PUBLIC_RAZORPAY_KEY_ID` | your `rzp_test_…` key for now |
   | `NEXT_PUBLIC_STORE_PHONE` | your number |
   | `NEXT_PUBLIC_STORE_EMAIL` | your email |
   | `NEXT_PUBLIC_STORE_WHATSAPP` | digits only, e.g. `919000000000` |

4. Deploy, then copy the resulting URL.

> `API_INTERNAL_URL`, not `NEXT_PUBLIC_API_BASE_URL`. The browser never calls the
> API directly — it calls `/api/proxy/*` on the Vercel origin, which attaches the
> access token from an httpOnly cookie so JavaScript can never read it. Only
> server-side code needs the API's address, so it is read at run time. Moving the
> API is then an environment variable change and a restart, not a rebuild.
>
> The `NEXT_PUBLIC_*` values are the opposite: Next.js inlines them into the
> browser bundle during the build. Changing one needs a redeploy, not just a save.

## 5. Close the loop

Go back to Render and set both to the real Vercel URL, then redeploy:

- `CORS_ORIGINS` = `https://<project>.vercel.app`
- `WEB_BASE_URL` = `https://<project>.vercel.app`

No trailing slash, and `https` not `http`. **This is the single most common
reason a deployment builds cleanly and then fails every request in the browser.**
If the site loads but nothing works and the browser console shows CORS errors,
this is why.

## 6. Email

Order confirmations matter more than they sound: a customer who gets no email
assumes the order failed and calls you.

> ### Email cannot work on Render's free tier
>
> Render blocks outbound traffic to SMTP ports 25, 465 and 587 on free web
> services ([changelog](https://render.com/changelog/free-web-services-will-no-longer-allow-outbound-traffic-to-smtp-ports)).
> No SMTP provider will help, Brevo included — the connection never leaves the
> instance.
>
> It fails in the worst possible way. Email is dispatched from a FastAPI
> background task, after the response has gone out, so the customer sees a
> successful order and is then never told anything. Nothing appears in the UI.
>
> While you are on free, set `EMAIL_BACKEND=console`. The rendered message is
> written to the Render log, so you can confirm the app tried and read exactly
> what it would have sent.
>
> Three ways out, in increasing order of effort:
>
> 1. **Render Starter, $7/month.** Paid instances are not blocked. The SMTP
>    settings below then work as written.
> 2. **Move to [one VPS](DEPLOY-LIGHTSAIL.md), $5/month.** Cheaper than Starter,
>    outbound SMTP allowed, and no Vercel commercial-use question either.
> 3. **Send over HTTPS instead of SMTP.** Brevo, Resend and SES all have HTTP
>    APIs on port 443, which nothing blocks. This needs a new backend alongside
>    `SmtpBackend` in `app/services/email_service.py`; the seam is already there,
>    since `EMAIL_BACKEND` selects between implementations.
>
> Content was rephrased for compliance with licensing restrictions.

Once you are on a paid instance, or a VPS:

1. Sign up at <https://www.brevo.com> (300 emails/day free) and create an SMTP key.
2. On Render:

   | Variable | Value |
   | --- | --- |
   | `EMAIL_BACKEND` | `smtp` |
   | `SMTP_HOST` | `smtp-relay.brevo.com` |
   | `SMTP_PORT` | `587` |
   | `SMTP_USERNAME` | your Brevo SMTP login |
   | `SMTP_PASSWORD` | your Brevo SMTP key |
   | `SMTP_USE_TLS` | `true` |
   | `EMAIL_FROM` | an address on a domain you have verified in Brevo |
   | `EMAIL_FROM_NAME` | `Abhinav Marketing` |

Verify your sending domain (SPF and DKIM) in Brevo. Without it, Gmail sends your
order confirmations to spam.

## 7. The scheduled job

**This one is not optional.** Stock is decremented when an order is created, on
purpose, so a customer cannot lose their basket while paying. Every abandoned
online checkout therefore holds stock until something releases it. Without this
job, items silently go out of stock and stay there.

Render cron services have no free instance type, which is why the cron block in
`render.yaml` is commented out rather than deleted — applying it alongside
`plan: free` fails. On the free stack,
`.github/workflows/expire-pending-payments.yml` does the same work on GitHub's
scheduler at no cost.

While the store is cash-on-delivery this job has nothing to do: stock is only
held pending payment by online orders. Set it up before enabling Razorpay.

Add one repository secret: **Settings > Secrets and variables > Actions > New
repository secret**, named `DATABASE_URL`, holding the same Neon string.

Then run it once by hand from the **Actions** tab with the dry-run box ticked, to
confirm it connects.

## 8. Razorpay

Test mode works immediately with `rzp_test_…` keys and needs no approval, so use
it while you are still showing the site to people.

For live payments, Razorpay reviews your website first. These pages already exist
and must be reachable at your public URL:

`/about`, `/contact`, `/terms`, `/privacy`, `/refund-policy`, `/delivery-area`

Replace the placeholder phone number, email and address in `/admin/settings`
before you submit. Razorpay rejects applications whose contact page is obviously
unfinished.

Add the webhook once you have live keys:

- URL: `https://abhinav-api.onrender.com/api/v1/webhooks/razorpay`
- Events: `payment.captured`, `payment.failed`, `order.paid`,
  `refund.processed`, `refund.failed`
- Secret: put the same value in `RAZORPAY_WEBHOOK_SECRET`

## What free costs you

Be honest with yourself about these before you point customers at it.

**The API sleeps.** Render spins a free service down after 15 minutes without
traffic, and the next request waits about a minute for it to wake. A customer who
opens your site cold sees a blank page for that minute and leaves. This alone
makes the free tier unsuitable for a shop you are advertising.

**Sleeping breaks webhooks.** If Razorpay posts a payment confirmation while the
API is asleep, the request can time out. Razorpay retries, and the app's webhook
handling is idempotent so nothing is double-counted, but an order can sit in
"awaiting payment" for a few minutes. The browser's own verify call usually
covers this; it is a real risk, not a guaranteed failure.

**Vercel Hobby is for non-commercial use.** Vercel's fair use guidelines restrict
Hobby to personal, non-commercial projects and require Pro for commercial use.
Previewing and testing is fine. The moment you are taking real orders, you need
Pro (about $20/month) to be within terms.

**0.5 GB of database.** Thousands of orders, not hundreds of thousands. Fine for
a year of a local shop; watch it.

**No managed backups worth the name.** Take your own dump, off-platform, on a
schedule. See the backup section in [`DEPLOYMENT.md`](DEPLOYMENT.md) — it applies
unchanged here, and matters *more* on a free tier, not less.

**Don't keep the free tier a secret from yourself.** Once real customers are
placing real orders, the always-on paid path is roughly $7/month for the Render
service plus ~$20/month for Vercel Pro. That is the actual price of not losing a
customer to a one-minute cold start.

## Keeping the API awake

You will be tempted to ping the service every 10 minutes to stop it sleeping.
Understand what that does: the free plan includes 750 instance-hours per month
and a month is about 730 hours, so a single always-awake service consumes
essentially the whole allowance. It works, for one service, with nothing spare.

It also violates the spirit of a free tier that exists so idle projects cost
Render nothing. If the app matters enough to keep awake around the clock, it
matters enough to pay $7 for.

## Once it is live

Walk the whole journey on the public URL, because none of the checks above prove
the two halves are talking to each other:

1. Register a new account and sign in.
2. Add something to the cart, open `/checkout`.
3. Add a real Visakhapatnam address; confirm the distance and delivery fee.
4. Place a cash-on-delivery order; confirm the email arrives.
5. Accept it in `/admin/orders` and advance it to delivered.
6. Confirm the customer's tracking page and emails keep up.

Then change the seeded admin password, and remove `SEED_ADMIN_PASSWORD` from the
Render environment.
