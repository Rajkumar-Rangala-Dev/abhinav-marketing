# Deploying to Google Cloud Run

Both the API and the web app run as containers on Cloud Run, with Postgres on
Neon. At a local shop's traffic this sits inside the always-free allowances.

Why Cloud Run rather than the Render/Vercel path in [`DEPLOY-FREE.md`](DEPLOY-FREE.md):

- **No one-minute cold start.** Render's free tier sleeps after 15 minutes idle
  and takes about a minute to wake. Cloud Run also scales to zero but is back in
  a couple of seconds.
- **No commercial-use restriction.** Vercel's Hobby plan is for non-commercial
  personal use only, which a real shop is not. Google Cloud is pay-as-you-go with
  a free allowance, not a hobby tier.

## Read this before you start

**A payment method is required.** There is no way around it: Cloud Run needs a
billing account, and signing up requires a card. Two things follow.

You will not be charged during the 90-day, $300 free trial. It does not silently
convert either — the trial ends only when you *manually* upgrade.

**But if you do nothing, on day 90 the trial account closes and your resources
stop.** Your client's shop goes offline, and after a 30-day grace period the
resources are deleted. So:

> Put a calendar reminder at **day 80** to upgrade to a paid billing account.

After upgrading, the always-free allowances still apply, so at this shop's scale
the bill should be zero. "Should be" is not "cannot be", which is why the cost
guardrails below are not optional.

**Put this in the client's Google account, not yours.** Add yourself as a user.
Otherwise you are personally liable for their hosting bill, and they cannot take
the shop with them if you part ways. Same principle as the Razorpay account.

## What it costs, honestly

| Service | Free allowance | This shop |
| --- | --- | --- |
| Cloud Run requests | 2,000,000 / month | ~60,000 at 2,000 page views a day |
| Cloud Run CPU | 180,000 vCPU-seconds / month | ~12,000 |
| Cloud Run memory | 360,000 GiB-seconds / month | well under |
| Cloud Build | 2,500 build-minutes / month | ~5 minutes per deploy |
| Neon Postgres | 0.5 GB, no expiry | thousands of orders |
| Brevo email | 300 / day | fine |

One thing genuinely does exceed its free tier:

**Artifact Registry gives only 0.5 GiB free.** The two images are 389 MB (API)
and 330 MB (web), so a single pair already sits slightly over, and every deploy
adds another version. At roughly $0.10 per GiB-month this is pennies — but it
grows without a cleanup policy, so set one in step 6.

## 1. Push to GitHub

Deploy from a repository, not from your laptop. The code has to live somewhere
for the handover anyway, the CI workflow only runs on GitHub, and the client's
developer must be able to deploy without your machine.

```bash
cd C:\Users\rajku\Desktop\abhinav-marketing
git remote add origin https://github.com/<you>/abhinav-marketing.git
git push -u origin main
```

Confirm no secrets went up — this must print nothing:

```bash
git ls-files | grep -E "\.env$|\.env\.local$"
```

## 2. Database on Neon

1. Sign up at <https://neon.com>, create a project in **AWS ap-south-1 (Mumbai)**.
2. Copy the **pooled** connection string.
3. Change the scheme to `postgresql+psycopg://` — SQLAlchemy needs it:

   ```
   postgresql+psycopg://user:pass@ep-xxx-pooler.ap-south-1.aws.neon.tech/neondb?sslmode=require
   ```

Keep `?sslmode=require`. Neon refuses unencrypted connections and the resulting
error reads like a wrong password.

## 3. Set up the project

```bash
gcloud auth login
gcloud config set project <PROJECT_ID>
gcloud config set run/region asia-south1          # Mumbai, closest to Visakhapatnam

gcloud services enable run.googleapis.com cloudbuild.googleapis.com \
    artifactregistry.googleapis.com secretmanager.googleapis.com
```

## 4. Store the secrets properly

Secret Manager, not `--set-env-vars`. Values passed as plain env vars are visible
to anyone who can describe the service.

```bash
# Generate a signing key first
python -c "import secrets; print(secrets.token_urlsafe(48))"

printf '%s' 'postgresql+psycopg://...'  | gcloud secrets create DATABASE_URL --data-file=-
printf '%s' '<generated key>'           | gcloud secrets create JWT_SECRET_KEY --data-file=-
printf '%s' '<brevo smtp login>'        | gcloud secrets create SMTP_USERNAME --data-file=-
printf '%s' '<brevo smtp key>'          | gcloud secrets create SMTP_PASSWORD --data-file=-
printf '%s' '<strong admin password>'   | gcloud secrets create SEED_ADMIN_PASSWORD --data-file=-
```

Grant the runtime service account read access:

```bash
PROJECT_NUMBER=$(gcloud projects describe <PROJECT_ID> --format='value(projectNumber)')
SA="$PROJECT_NUMBER-compute@developer.gserviceaccount.com"

for S in DATABASE_URL JWT_SECRET_KEY SMTP_USERNAME SMTP_PASSWORD SEED_ADMIN_PASSWORD; do
  gcloud secrets add-iam-policy-binding "$S" \
    --member="serviceAccount:$SA" --role=roles/secretmanager.secretAccessor
done
```

## 5. Deploy the API

The first deploy is by hand, so you can see it work before automating.

```bash
gcloud run deploy abhinav-api \
  --source ./api \
  --region asia-south1 \
  --allow-unauthenticated \
  --port 8000 \
  --memory 512Mi \
  --cpu 1 \
  --min-instances 0 \
  --max-instances 3 \
  --set-env-vars "ENVIRONMENT=production,DEBUG=false,WEB_CONCURRENCY=1,EMAIL_BACKEND=smtp,SMTP_HOST=smtp-relay.brevo.com,SMTP_PORT=587,SMTP_USE_TLS=true,EMAIL_FROM=orders@yourdomain.in,EMAIL_FROM_NAME=Abhinav Marketing,STORE_NAME=Abhinav Marketing" \
  --set-secrets "DATABASE_URL=DATABASE_URL:latest,JWT_SECRET_KEY=JWT_SECRET_KEY:latest,SMTP_USERNAME=SMTP_USERNAME:latest,SMTP_PASSWORD=SMTP_PASSWORD:latest,SEED_ADMIN_PASSWORD=SEED_ADMIN_PASSWORD:latest"
```

`--max-instances 3` matters. It is the difference between a surprise bill being
impossible and merely unlikely.

Note the URL it prints, e.g. `https://abhinav-api-xxxx.asia-south1.run.app`.

### Migrations and the first seed

The container deliberately does not migrate on startup — with more than one
instance they would race each other. Run them once as a Cloud Run job:

```bash
gcloud run jobs create abhinav-migrate \
  --source ./api --region asia-south1 \
  --command alembic --args upgrade,head \
  --set-secrets "DATABASE_URL=DATABASE_URL:latest,JWT_SECRET_KEY=JWT_SECRET_KEY:latest" \
  --set-env-vars ENVIRONMENT=production

gcloud run jobs execute abhinav-migrate --region asia-south1 --wait
```

Then seed the catalogue and the admin account:

```bash
gcloud run jobs create abhinav-seed \
  --source ./api --region asia-south1 \
  --command python --args -m,app.seed \
  --set-secrets "DATABASE_URL=DATABASE_URL:latest,JWT_SECRET_KEY=JWT_SECRET_KEY:latest,SEED_ADMIN_PASSWORD=SEED_ADMIN_PASSWORD:latest" \
  --set-env-vars ENVIRONMENT=production

gcloud run jobs execute abhinav-seed --region asia-south1 --wait
```

The seed refuses to run in production if `SEED_ADMIN_PASSWORD` is the development
default or shorter than 12 characters. That is intentional — without it a fresh
production database gets an admin account whose password is published in this
repository.

Do not pass `--demo`. It creates a fake customer with a known password.

Check it came up:

```bash
curl https://abhinav-api-xxxx.asia-south1.run.app/ready
```

## 6. Deploy the web app

`NEXT_PUBLIC_*` values are **inlined at build time**, so they are build
arguments. Setting them as Cloud Run env vars does nothing, and the failure is
invisible until the browser calls the wrong address.

```bash
API_URL=https://abhinav-api-xxxx.asia-south1.run.app

gcloud builds submit ./web \
  --tag asia-south1-docker.pkg.dev/<PROJECT_ID>/cloud-run-source-deploy/abhinav-web \
  --substitutions _API=$API_URL
```

Simpler for the first pass — build locally and push, since you already have the
image working:

```bash
gcloud auth configure-docker asia-south1-docker.pkg.dev
gcloud artifacts repositories create abhinav --repository-format=docker --location=asia-south1

IMG=asia-south1-docker.pkg.dev/<PROJECT_ID>/abhinav/web:v1

docker build ./web -t $IMG \
  --build-arg NEXT_PUBLIC_SITE_URL=https://shop.yourdomain.in \
  --build-arg "NEXT_PUBLIC_STORE_PHONE=+91 98765 43210" \
  --build-arg NEXT_PUBLIC_STORE_EMAIL=orders@yourdomain.in \
  --build-arg NEXT_PUBLIC_STORE_WHATSAPP=919876543210

docker push $IMG

gcloud run deploy abhinav-web \
  --image $IMG --region asia-south1 \
  --allow-unauthenticated --port 8080 \
  --set-env-vars "API_INTERNAL_URL=$API_URL" \
  --memory 512Mi --cpu 1 --min-instances 0 --max-instances 3
```

The API's address is a **runtime** variable, not a build argument. Only
server-side code needs it — the browser calls `/api/proxy/*` on this origin
instead — so it is read per request. That means pointing the web app at a
different API is `--update-env-vars` and a new revision, with no rebuild.

Leave `NEXT_PUBLIC_RAZORPAY_KEY_ID` unset while the shop is cash-on-delivery
only. With no key and the setting off, the option stays hidden either way.

### Stop the registry growing

```bash
cat > policy.json <<'EOF'
[{"name":"keep-recent","action":{"type":"Keep"},"mostRecentVersions":{"keepCount":3}},
 {"name":"delete-old","action":{"type":"Delete"},"condition":{"olderThan":"30d"}}]
EOF

gcloud artifacts repositories set-cleanup-policies abhinav \
  --location=asia-south1 --policy=policy.json
```

Without this, every deploy leaves a ~350 MB image behind forever.

## 7. Close the loop

Point the API at the web app, or every browser request fails on CORS:

```bash
WEB_URL=https://abhinav-web-xxxx.asia-south1.run.app

gcloud run services update abhinav-api --region asia-south1 \
  --update-env-vars "CORS_ORIGINS=$WEB_URL,WEB_BASE_URL=$WEB_URL,API_BASE_URL=$API_URL"
```

No trailing slash, and `https` not `http`. **This is the single most common
reason a deployment builds cleanly and then fails every request in the browser.**
If the site loads but nothing works and the console shows CORS errors, it is
this.

## 8. Cost guardrails — do not skip

```bash
gcloud billing budgets create \
  --billing-account=<BILLING_ACCOUNT_ID> \
  --display-name="Abhinav Marketing" \
  --budget-amount=100INR \
  --threshold-rule=percent=0.5 --threshold-rule=percent=0.9 --threshold-rule=percent=1.0
```

Also confirm in the console that both services show **Request-based billing**
(the default), so you are only charged while actually serving requests.

## 9. Continuous deployment

Once the manual deploy works, wire it up so pushing to `main` deploys:

```bash
gcloud builds triggers create github \
  --name=abhinav-api --repo-name=abhinav-marketing --repo-owner=<you> \
  --branch-pattern='^main$' --included-files='api/**' \
  --build-config=api/cloudbuild.yaml
```

Scope triggers with `--included-files` so an API change does not rebuild the web
app and burn build minutes twice.

## 10. The scheduled job

Only needed once online payment is on, but wire it up so it is not forgotten.
Stock is reserved when an order is created, so abandoned prepaid checkouts hold
stock until this releases it.

```bash
gcloud run jobs create abhinav-expire-payments \
  --source ./api --region asia-south1 \
  --command python --args -m,app.jobs.expire_pending_payments \
  --set-secrets "DATABASE_URL=DATABASE_URL:latest,JWT_SECRET_KEY=JWT_SECRET_KEY:latest" \
  --set-env-vars ENVIRONMENT=production

gcloud scheduler jobs create http abhinav-expire-payments-schedule \
  --location asia-south1 --schedule "*/15 * * * *" \
  --uri "https://asia-south1-run.googleapis.com/apis/run.googleapis.com/v1/namespaces/<PROJECT_ID>/jobs/abhinav-expire-payments:run" \
  --http-method POST --oauth-service-account-email "$SA"
```

## 11. Custom domain

Cloud Run's own URLs work, but a shop needs its own name.

```bash
gcloud run domain-mappings create --service abhinav-web --domain shop.yourdomain.in --region asia-south1
gcloud run domain-mappings create --service abhinav-api --domain api.yourdomain.in --region asia-south1
```

Add the DNS records it prints. TLS is provisioned automatically. Then update
`CORS_ORIGINS`, `WEB_BASE_URL` and `NEXT_PUBLIC_SITE_URL` to the real domain —
the last one needs a web rebuild, since it is baked in.

## Verify

```bash
curl https://api.yourdomain.in/ready          # database reachable
curl https://api.yourdomain.in/api/v1/store   # settings load
curl https://api.yourdomain.in/api/v1/products
```

Then walk the journey on the real site, because none of the above proves the two
halves talk to each other:

1. Register, sign in
2. Add items, open `/checkout`
3. Add a Visakhapatnam address; check the distance and delivery fee
4. Place a cash-on-delivery order; confirm the email arrives
5. Accept it in `/admin/orders`, advance to delivered
6. Confirm the customer's tracking page and emails keep up

Finally, change the admin password and remove `SEED_ADMIN_PASSWORD`:

```bash
gcloud run services update abhinav-api --region asia-south1 \
  --remove-secrets SEED_ADMIN_PASSWORD
```

## Troubleshooting

| Symptom | Cause |
| --- | --- |
| Site loads, every API call fails | `CORS_ORIGINS` does not exactly match the web URL |
| Container fails to start | Not listening on `$PORT`, or `HOSTNAME` is not `0.0.0.0` |
| `/ready` fails, `/health` passes | Database unreachable: check the scheme is `postgresql+psycopg://` and `sslmode=require` is present |
| Pages render but hold no data | `API_INTERNAL_URL` is unset, so the server fell back to `localhost:8000`. The service log carries a one-line warning saying exactly this |
| Password reset links point at localhost | `WEB_BASE_URL` still at its development default |
| First request of the day is slow | Scale to zero. Set `--min-instances 1` to remove it, but that bills continuously |
