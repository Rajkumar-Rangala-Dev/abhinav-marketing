# Deploying Abhinav Marketing to AWS Lightsail

From a bare Linux instance to a live store on your own domain, with HTTPS and
nightly backups. About 45 minutes, most of it waiting.

Lightsail is used here because it is EC2 with a fixed monthly price and the
networking already assembled. Nothing in this guide is specific to it: the same
steps work on EC2, Hetzner, DigitalOcean or any VPS. Only the console clicks in
step 1 differ.

## Why a single VPS rather than serverless

Worth understanding before you commit, because it explains the shape of
everything that follows.

This app does two things that fit a plain server and fight a serverless one:

- **Order emails are sent after the response.** The API replies to the customer
  immediately and dispatches the confirmation email in a FastAPI background
  task. Lambda and Cloud Run freeze a container the moment it responds, so those
  emails would silently never send. Silently is the problem: orders would look
  fine and no one would be told.
- **Next.js renders on the server.** Putting it on Lambda means OpenNext,
  CloudFront and S3 — three more moving parts to hand over.

On one box, `docker compose up` is the whole deployment and Postgres is a
loopback hop away.

The trade is that you own patching, and one box means downtime during a reboot.
For a single-city grocery shop taking cash on delivery, that is the right trade.

---

## What you need first

- An AWS account. Indian cards frequently fail on Google Cloud and Azure;
  **AWS India accepts UPI**, for signup and for monthly billing.
- A domain. Any registrar.
- The repository, and the ability to run `git clone` on the server.
- SMTP credentials that work. See [Email](#email--do-not-skip-this).

### Cost

| | |
|---|---|
| Lightsail 1 GB / 2 vCPU / 40 GB, Mumbai | $5/month, about ₹440 |
| Static IP | free while attached |
| Domain | ₹700–1,200/year |

A new AWS account gets $100 in credits, plus $100 more as you complete
onboarding tasks, which covers roughly the first six months.

> **Put a reminder in your calendar for month six.** The credits end, or expire,
> whichever comes first, and the card is then charged. This has surprised people.

The 1 GB instance runs Postgres, the API, Next.js and Caddy together. It is
enough, but it is not roomy. If the store grows past a few hundred orders a day,
move to the 2 GB plan ($10) before tuning anything else.

---

## 1. Create the instance

In the Lightsail console:

1. **Create instance**
2. Region: **Mumbai (ap-south-1)**. Closest to Visakhapatnam; every millisecond
   here is paid by every customer.
3. Platform **Linux/Unix**, blueprint **Ubuntu 24.04 LTS**.
   Pick the plain OS, not a Docker blueprint: those ship an old Docker and
   opinions you will have to undo.
4. Plan: **$5/month** (1 GB RAM, 2 vCPU, 40 GB SSD).
5. Name it `abhinav-marketing`, then **Create**.

### Give it a static IP

Without this the address changes on every stop/start and your DNS quietly points
at nothing.

**Networking → Create static IP → attach to `abhinav-marketing`.** Note the
address; it is referred to below as `YOUR_IP`.

### Open the firewall

**Networking → IPv4 Firewall.** You want exactly:

| Application | Protocol | Port |
|---|---|---|
| SSH | TCP | 22 |
| HTTP | TCP | 80 |
| HTTPS | TCP | 443 |

Delete anything else. In particular **do not open 5432**: Postgres is reachable
only from inside the Docker network by design, and an exposed Postgres on a
public IP gets found by scanners within hours.

---

## 2. Point the domain at it

At your registrar, create two A records:

| Type | Name | Value |
|---|---|---|
| A | `@` | `YOUR_IP` |
| A | `www` | `YOUR_IP` |

**Do this before step 6.** Caddy proves it controls the domain by answering a
challenge on port 80. If DNS has not propagated, issuance fails, and Let's
Encrypt rate-limits repeated failures for an hour.

Check it has taken effect:

```bash
dig +short abhinavmarketing.in
```

You want `YOUR_IP` back. Give it 5–30 minutes.

---

## 3. Install Docker

SSH in (the Lightsail browser terminal works, or use your own key):

```bash
ssh ubuntu@YOUR_IP
```

Install Docker from Docker's own repository. Ubuntu's `docker.io` package is
older and ships a `docker-compose` that predates the `compose` subcommand:

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl git
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
  -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc

echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] \
https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo $VERSION_CODENAME) stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io \
  docker-buildx-plugin docker-compose-plugin
```

Let your user run Docker without `sudo`:

```bash
sudo usermod -aG docker $USER
newgrp docker          # or log out and back in
docker compose version # expect v2.x
```

### Add swap

**Do not skip this.** The 1 GB instance cannot complete a Next.js production
build in RAM. Without swap the build is killed by the OOM killer partway
through, and the error it leaves behind ("signal 9", "killed") does not mention
memory at all.

```bash
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
free -h   # confirm 2Gi of swap
```

---

## 4. Get the code

```bash
git clone https://github.com/Rajkumar-Rangala-Dev/abhinav-marketing.git
cd abhinav-marketing
```

Private repository? Either use a
[deploy key](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/managing-deploy-keys)
or `gh auth login` first.

---

## 5. Configure

```bash
cp .env.prod.example .env
nano .env
```

Every field is documented in the file. The ones that will stop the deployment,
or worse, look fine while being wrong:

### Secrets — generate, never invent

```bash
openssl rand -base64 24                                    # POSTGRES_PASSWORD
python3 -c "import secrets; print(secrets.token_urlsafe(48))"  # JWT_SECRET_KEY
```

`JWT_SECRET_KEY` signs every session. If it leaks, change it: that signs
everyone out, which is the correct response.

### The domain

```ini
SITE_DOMAIN=abhinavmarketing.in
SITE_ADDRESS=abhinavmarketing.in, www.abhinavmarketing.in
```

`SITE_DOMAIN` is the bare hostname, no scheme and no trailing slash. It builds
the public URLs and pins CORS to exactly this origin.

> **A CORS mismatch is the single most common failed deploy.** The origin must
> match exactly — `https` not `http`, no trailing slash, and the same host the
> customer typed. A mismatch produces a site that renders and then fails on its
> first action, with the real cause visible only in the browser console.

### Email — do not skip this

```ini
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=orders@abhinavmarketing.in
SMTP_PASSWORD=your-app-password
SMTP_USE_TLS=true
EMAIL_FROM=orders@abhinavmarketing.in
```

Without working SMTP **the app still takes orders and no one is told** — not the
customer, not the shop. There is no error on screen.

Gmail needs an [App Password](https://myaccount.google.com/apppasswords), not
the account password, and will land in spam more often than a proper sender.
For a real store use a transactional provider (Amazon SES in `ap-south-1`,
Brevo, Resend) and set SPF and DKIM on the domain.

Lightsail allows outbound SMTP. Several platforms-as-a-service block ports
25/465/587 outright, which is why this app is not on Render's free tier.

### Contact details

`STORE_PHONE` and `STORE_EMAIL` appear on the contact page and in order emails.
The defaults are placeholders (`+91 90000 00000`) and must be replaced before
go-live.

---

## 6. Start it

```bash
docker compose -f docker-compose.prod.yml up -d --build
```

The first run takes 10–20 minutes on a 1 GB instance: it compiles the Next.js
bundle and installs the Python dependency set. Later deploys are minutes.

What happens, in order: Postgres starts and becomes healthy → `migrate` runs
`alembic upgrade head` and exits → the API starts → web starts → Caddy starts
and requests certificates.

Watch it:

```bash
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml logs -f
```

`migrate` showing `Exited (0)` is correct. It is a one-shot job, deliberately
separate from the API so that a second API replica can never race it.

### Load the catalogue

The database starts empty. Seed the categories, products and the admin account:

```bash
docker compose -f docker-compose.prod.yml exec api python -m app.seed
```

This refuses to run with a weak `SEED_ADMIN_PASSWORD` when
`ENVIRONMENT=production` — under 12 characters, or left at the default. That is
intentional: a known admin password on a public site is a matter of hours.

### Check it

```bash
curl -I https://abhinavmarketing.in
```

`HTTP/2 200` means you are live. Then in a browser:

- `/` — products load
- `/products` — catalogue and filters
- `/login` — sign in as the seeded admin
- `/admin` — dashboard

Certificates take 10–60 seconds on first boot. A browser warning during that
window is normal; `docker compose logs caddy` shows progress.

---

## 7. Before you hand it over

### Change the admin password

Sign in, then **/account → change password**. Then clear `SEED_ADMIN_PASSWORD`
from `.env`; it is only read by the seed command.

### Fill in the real store details

**/admin/settings**, all of it: address, phone, delivery radius, delivery fee,
free-delivery threshold, opening hours, store coordinates. These are database
settings, not environment variables, so the client can change them later without
a deploy — and the placeholders are visible to customers until they do.

### Enable backups

```bash
chmod +x ops/backup.sh ops/restore.sh
mkdir -p ~/backups
./ops/backup.sh          # run once by hand; confirm it writes a file
crontab -e
```

Add, with absolute paths, because cron's `PATH` is nearly empty:

```cron
30 2 * * * /home/ubuntu/abhinav-marketing/ops/backup.sh >> /home/ubuntu/backups/backup.log 2>&1
```

14 nightly dumps are kept. Each is verified with `pg_restore --list` before being
counted as good, because `pg_dump` can exit zero having written something
unusable.

> **Copy them off the machine.** Dumps on the same disk as the database survive
> an accidental deletion but not a lost instance. Either enable **Lightsail
> automatic snapshots** (console → instance → Snapshots, ~$0.05/GB/month) or sync
> to S3:
>
> ```bash
> aws s3 sync ~/backups s3://your-bucket/abhinav/ --storage-class STANDARD_IA
> ```

### Rehearse a restore

Do this once, now, while nothing is at stake:

```bash
./ops/restore.sh --dry-run ~/backups/abhinav-YYYYMMDD-HHMMSS.dump
```

It verifies the archive and reports how many tables it holds, changing nothing.
An untested backup is a guess.

### Turn on unattended security updates

```bash
sudo apt-get install -y unattended-upgrades
sudo dpkg-reconfigure --priority=low unattended-upgrades
```

---

## Day-to-day

### Deploy a change

```bash
cd ~/abhinav-marketing
git pull
docker compose -f docker-compose.prod.yml up -d --build
```

Migrations run automatically, before the API starts.

### Logs

```bash
docker compose -f docker-compose.prod.yml logs -f api
docker compose -f docker-compose.prod.yml logs -f web
docker compose -f docker-compose.prod.yml logs -f caddy
docker compose -f docker-compose.prod.yml logs --since 1h api
```

### Restart one service

```bash
docker compose -f docker-compose.prod.yml restart api
```

### Reach the API docs

`/docs` is deliberately not exposed publicly. Tunnel to it:

```bash
ssh -L 8000:localhost:8000 ubuntu@YOUR_IP
# then, on the server:
docker compose -f docker-compose.prod.yml exec api \
  sh -c 'curl -s localhost:8000/openapi.json' > /tmp/openapi.json
```

### Open a database shell

```bash
docker compose -f docker-compose.prod.yml exec db \
  psql -U abhinav -d abhinav_marketing
```

### Switch payments on later

The store is cash-on-delivery. When the client wants online payment:

1. Put real Razorpay keys in `.env`, then
   `docker compose -f docker-compose.prod.yml up -d api`.
2. Add the webhook in the Razorpay dashboard:
   `https://abhinavmarketing.in/api/v1/webhooks/razorpay`, and put the signing
   secret in `RAZORPAY_WEBHOOK_SECRET`.
3. Enable it in **/admin/settings**.

The Razorpay account must belong to the client. RBI rules tie a merchant account
to the entity actually receiving the money; it cannot sit in your name.

Online payments have **never been exercised against live keys** on this
deployment. Place one real low-value order and refund it before advertising it.

---

## When something is wrong

### The site does not load at all

```bash
docker compose -f docker-compose.prod.yml ps
```

Anything not `running` (except `migrate`, which should be `Exited (0)`) — read
its logs.

### Certificates will not issue

```bash
docker compose -f docker-compose.prod.yml logs caddy | grep -i -E 'error|certificate'
```

Almost always one of:

- DNS does not point at this instance yet. `dig +short yourdomain.com`.
- Port 80 is closed in the Lightsail firewall. Caddy needs it for the challenge
  even though the site ends up on 443.
- `SITE_ADDRESS` lists a name that does not resolve here. Every name in it must
  resolve to this instance.

### The site loads but nothing works

Open the browser console. `CORS` errors mean `SITE_DOMAIN` does not match the
origin you are visiting — check scheme and trailing slash, then
`docker compose -f docker-compose.prod.yml up -d api`.

### Orders are placed but no email arrives

```bash
docker compose -f docker-compose.prod.yml logs api | grep -i -E 'smtp|email'
```

Check `SMTP_HOST`, `SMTP_PORT` and `SMTP_USE_TLS`, and that the provider allows
the account to send. Gmail App Passwords expire when the Google password
changes.

### The build is killed partway through

The OOM killer, every time. Confirm swap exists:

```bash
free -h
```

If `Swap` shows `0B`, go back and add it.

### Out of disk

```bash
df -h
docker system df
docker builder prune -af      # safe; only discards build cache
```

Docker build cache grows without bound across deploys and is the usual culprit.

---

## What this deployment does not do

State these plainly at handover rather than letting them be discovered:

- **One instance, so a reboot is downtime.** Minutes, during `apt` upgrades or a
  Lightsail maintenance event. There is no second machine to fail over to.
- **Backups are local unless you add snapshots or S3.** Documented above; it is
  one command and it is not done for you.
- **Live payments have never run.** Razorpay is integrated and tested against
  test keys only.
- **No accessibility audit.** The UI was built with semantic markup, keyboard
  navigation and `prefers-reduced-motion` honoured, but no automated axe pass or
  screen-reader testing has been done.
- **Product photos are placeholders.** Five placeholder SVGs stand in for 19
  products.
