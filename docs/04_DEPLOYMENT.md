# Deployment guide (Phase 15)

**Read this first - what is and is not tested**

| Piece | State |
|-------|-------|
| Nginx config | Tested with real Nginx against a stub backend: redirects, TLS rejection of unknown hosts, login rate limit, header forwarding, WebSocket upgrade, secret kept out of the access log |
| Backup and restore scripts | Tested with a stand-in for Docker (file names, owner-only permissions, pruning, empty-dump abort, restore confirmation). Not yet run against a real MongoDB |
| Compose file, env templates, CI | Structure and variable names checked. **Not yet run on a real server or in GitHub Actions** |
| Dockerfile | Unchanged since Phase 11 and not built by me. The CI job builds it on every push |
| Whole stack on a real server | **Not done.** Deploy to a staging server first and work through section 5 |

**Not part of this deployment:** the web dashboard. The `frontend/` folder does not exist yet (see
`02_ROADMAP.md`), so there is no frontend image and Nginx forwards everything to the API. What you
can use after deploying: the API, and the browser voice simulator at `/simulator`.

Redis and a separate ChromaDB container are **not deployed** on purpose: the current code does not use
them (one backend process, ChromaDB embedded in it, rate limits and the notification worker in memory).
They are in `docker-compose.yml` for development only.

---

## 1. What runs where

```
Internet --> Nginx (ports 80, 443) --> backend (FastAPI, embedded ChromaDB, notification worker)
                                          |--> MongoDB  (private network only)
                                          |--> Ollama   (private network only)
```

Only Nginx has published ports. MongoDB, Ollama and the backend are reachable only from inside the
Docker network. Verify this after deploying (section 5, step 8).

The backend runs **one worker process on purpose**. Do not scale it to several containers or workers
without first moving rate limiting, the notification worker and ChromaDB out of the process.

## 2. Server requirements

- Linux server with Docker Engine and the Compose plugin ([install guide](https://docs.docker.com/engine/install/)).
- A domain name pointing at the server (A record).
- Ports 80 and 443 open to the internet. SSH (22) open only to you if you can.
- At least 16 GB RAM and 40 GB disk. The language model and speech models run on this machine.
  **Test reply delay before promising anything:** CPU-only inference can be too slow for a phone
  call. Options if it is: a smaller model, a GPU server, or a cloud language-model adapter (not built yet).

## 3. The three environments

| | Development | Staging | Production |
|---|---|---|---|
| Where | Your computer | A separate server | A separate server |
| Compose file | `docker-compose.yml` (databases only) | `docker-compose.prod.yml` | `docker-compose.prod.yml` |
| Settings file | `.env` from `.env.example` | `.env` from `deploy/staging.env.example` | `.env` from `deploy/production.env.example` |
| `APP_ENV` | development | staging (set by `DEPLOY_ENV=staging`) | production (the default) |
| API docs (`/docs`) | visible | hidden | hidden |
| Weak `JWT_SECRET` | warning | **app refuses to start** | **app refuses to start** |
| Email / WhatsApp | console log | console log (nothing sent) | real providers |
| Billing keys | test | test | live |
| Data retention | 90 days | 7 days | 90 days (your choice) |

Never copy production data into staging: it contains real people's personal data. Use made-up data.
Use different secrets in each environment. If one leaks, the others stay safe.

## 4. Settings you must fill in

In `.env` on the server (the template tells you which ones):

| Setting | Meaning |
|---|---|
| `DOMAIN` | e.g. `voice.example.com` |
| `FRONTEND_URL` | `https://voice.example.com` (used for CORS) |
| `MONGO_USER`, `MONGO_PASSWORD` | database login. Letters, digits, `-` and `_` only (it goes inside a URL) |
| `JWT_SECRET` | 32+ random characters |

Make a secret: `python3 -c "import secrets; print(secrets.token_urlsafe(32))"`

Gotcha: `MONGO_USER` and `MONGO_PASSWORD` are only applied the **first time** the database starts.
Changing them later in `.env` does not change the database's real password. To change it, use
`mongosh` inside the container, or wipe the volume (which deletes all data).

## 5. First deployment, step by step

Do this on **staging** first.

**1. DNS.** Point `staging.voice.example.com` at the server and wait until `ping` shows its address.

**2. Get the code and settings.**

    git clone https://github.com/barmanakash/AI-Voice-Receptionist-.git avr && cd avr
    cp deploy/staging.env.example .env        # production: deploy/production.env.example
    chmod 600 .env
    nano .env                                  # fill in DOMAIN, MONGO_*, JWT_SECRET, FRONTEND_URL

**3. Firewall.** Allow 22, 80, 443 only (for example with `ufw`). Docker publishes its own ports
around `ufw`, which is why this stack publishes only 80 and 443 and nothing else.

**4. Certificate (first time).** Nginx cannot start without one, so get it before starting the stack.
Port 80 must be free:

    docker run --rm -p 80:80 -v "$PWD/deploy/certs:/etc/letsencrypt" certbot/certbot \
      certonly --standalone -d staging.voice.example.com

Expected: "Successfully received certificate". The files appear under `deploy/certs/live/<domain>/`.

**5. Start.**

    docker compose -f docker-compose.prod.yml up -d --build
    docker compose -f docker-compose.prod.yml ps

Expected: `mongodb`, `ollama` and `backend` show `healthy` (the backend takes up to a minute), then
`nginx` shows `running`. The first build is slow because it installs the speech packages.

**6. Models.** These are large downloads and only needed once (they live in Docker volumes):

    docker compose -f docker-compose.prod.yml exec ollama ollama pull qwen2.5:7b
    docker compose -f docker-compose.prod.yml exec ollama ollama pull nomic-embed-text
    docker compose -f docker-compose.prod.yml exec backend \
      python -m piper.download_voices en_US-lessac-medium hi_IN-pratham-medium --data-dir models/piper
    docker compose -f docker-compose.prod.yml restart backend

The speech-to-text model downloads itself on first use, so the first voice request is slow.

**7. Check it is up.**

    curl https://staging.voice.example.com/health

Expected:

    {"status":"ok","env":"staging","telephony_provider":"simulator","dependencies":{"mongodb":"ok"}}

`"status":"degraded"` means MongoDB is unreachable (see Troubleshooting).

**8. Check what must NOT work.**

    curl -i https://staging.voice.example.com/docs                       # expect 404 (docs are hidden)
    curl -i http://staging.voice.example.com/health                      # expect 301 redirect to https
    curl -i -H "Host: other.example" https://SERVER_IP/ --insecure       # expect: connection closed, no answer
    nc -zv SERVER_IP 27017                                               # expect: refused / timeout (MongoDB private)
    nc -zv SERVER_IP 11434                                               # expect: refused / timeout (Ollama private)

Run the last two from a different machine, not from the server itself.

**9. Check the app works.**

    curl -s -X POST https://staging.voice.example.com/auth/register -H "Content-Type: application/json" \
      -d '{"email":"owner@test.example","password":"Password123","full_name":"Test Owner","business_name":"Test Clinic"}'

Expected: HTTP 201 with access and refresh tokens. Then open `https://staging.voice.example.com/simulator`.
Finish business setup through the API, then talk to the receptionist as in the README.
When a staging test is finished, delete the test organization's data or wipe the staging volumes.

**10. Backups.** Set them up now (section 8), not later.

**11. Production** is the same steps with `deploy/production.env.example`, after staging has passed
and the go-live checklist (section 10) is done.

## 6. Updating and rolling back

    bash deploy/backup.sh                        # always back up first
    git pull
    docker compose -f docker-compose.prod.yml up -d --build

The app creates its database indexes when it starts. There is no separate migration step.

Roll back: `git log --oneline`, then `git checkout <earlier-commit>` and run the `up -d --build` line
again. If a release changed how data is stored, restoring the matching backup may also be needed;
release notes should say so. Updating restarts the backend, so **calls in progress are dropped**.
Update outside business hours.

Pin exact versions for `nginx`, `ollama/ollama` and `mongo` in the compose file after your first
successful deployment, so a rebuild cannot silently pick up a new major version.

## 7. Certificate renewal (every 60 days)

Certificates last 90 days. Renewal needs port 80, so Nginx is stopped for a few seconds and
**calls in progress are dropped**. Do it at a quiet time:

    docker compose -f docker-compose.prod.yml stop nginx
    docker run --rm -p 80:80 -v "$PWD/deploy/certs:/etc/letsencrypt" certbot/certbot renew
    docker compose -f docker-compose.prod.yml start nginx

Set a calendar reminder. An expired certificate takes the whole service offline, and Exotel will
stop reaching you.

## 8. Backup and recovery

**What is backed up.** MongoDB holds everything that matters (accounts, businesses, calls,
transcripts, appointments, leads, extracted document text). ChromaDB is a search index that can be
rebuilt with the document reprocess endpoint, so its copy is best effort. Uploaded files themselves
are not kept, only their extracted text, so keep your own originals.

**Run a backup** (the script is `deploy/backup.sh`):

    bash deploy/backup.sh

It writes `deploy/backups/mongo-<date>.gz` and `chroma-<date>.tgz`, readable only by you, and deletes
files older than 14 days (`KEEP_DAYS=30 bash deploy/backup.sh` to change). If the database dump comes
back empty it stops with an error and leaves nothing behind.

**Run it daily** with cron (`crontab -e`), at a quiet hour:

    0 3 * * * cd /home/YOU/avr && bash deploy/backup.sh >> deploy/backups/backup.log 2>&1

**Copy backups off the server, encrypted.** A backup on the same disk is lost with the server.
Backups contain personal data, so encrypt before they leave. Either let the script do it
(`BACKUP_GPG_RECIPIENT=you@example.com bash deploy/backup.sh`, after importing your public key) or
use a tool that encrypts, such as `restic` or `rclone crypt`. Keep the decryption key somewhere else.

**What you can lose:** with a daily backup, up to 24 hours of data. Back up more often if that is too much.

**Restore** (this replaces the current database):

    bash deploy/restore.sh deploy/backups/mongo-2027-01-05_030000.gz

It asks you to type `restore` before doing anything. Afterwards check `/health`, then re-index
documents with the reprocess endpoint if answers from uploaded files look wrong.

**Practise a restore on staging before you rely on it.** A backup you have never restored is only a hope.

**Delete old backups on schedule.** They keep personal data alive after the live data has been deleted
under your retention rules.

## 9. Logs and monitoring

**Logs.**

    docker compose -f docker-compose.prod.yml logs -f backend
    docker compose -f docker-compose.prod.yml logs --since 1h nginx

Docker keeps up to 5 files of 10 MB per service and then deletes the oldest. Every write request
(POST, PUT, DELETE) leaves one audit line with method, path, status and client address. The telephony
callback path contains a secret, so it is shown as `/telephony/[redacted]` and Nginx does not log it
at all. Check your logs for personal data before sharing them or sending them to any outside service.

**Uptime check.** Point an external monitor at `https://YOUR_DOMAIN/health` and alert on the response
**body**, not only the status code. `/health` answers 200 even when MongoDB is down; the body says
`"status":"degraded"`.

**Error monitoring (optional, off by default).** Set `SENTRY_DSN` to send error reports to Sentry.
Before you do:

- Sentry is a third-party service. Decide whether sending error reports to it is acceptable for your
  data protection obligations, and pick its data region accordingly.
- The app turns off request bodies, headers, cookies, query strings, user details, local variables
  and tracing, removes the telephony secret from everything it sends, and drops server access-log
  breadcrumbs (`backend/app/core/monitoring.py`, covered by `tests/test_monitoring.py`).
- **Still sent:** the text of exception messages and of error log lines, file names and stack traces.
  If an error message happens to contain a caller's details, that text goes to Sentry. Review the
  first reports you receive.
- Use a separate Sentry project for staging.

**Also watch** disk space (`df -h`, Docker volumes grow), memory (`docker stats`), and certificate
expiry.

## 10. Go-live checklist (production)

Technical:

- [ ] Staging passed every step in section 5, including the "must NOT work" checks
- [ ] `.env` is `chmod 600`, not in git (`git status` is clean), secrets differ from staging
- [ ] `JWT_SECRET` and `MONGO_PASSWORD` are long and random
- [ ] A backup ran, was copied off the server encrypted, and **a restore was practised**
- [ ] The uptime check is live and someone receives its alerts
- [ ] Reply delay measured with your real model on your real server, and acceptable
- [ ] Certificate renewal is in a calendar
- [ ] `EMAIL_PROVIDER=smtp` and a verified sending address, if emails must really be sent
- [ ] Razorpay live keys and the webhook URL set, and one test subscription completed
- [ ] **Decide who may sign up.** `POST /auth/register` is open to the internet and email addresses
      are not verified (there is no email verification or password reset yet). Anyone can create an
      organization and use its free-trial minutes. Until that is added, consider restricting access
      (for example an Nginx allow-list) or watching sign-ups closely
- [ ] If using real telephony: the first-call checks in `03_TELEPHONY.md` passed, and Exotel's IP
      ranges are allowed in the firewall

Legal and privacy (**the project's author is not a lawyer; get qualified advice**). Check at least:

- [ ] Indian data protection requirements (DPDP Act): notice, consent, purpose, retention, deletion,
      breach handling, and a contact for people's requests
- [ ] Telecom rules for calling and for AI-assisted calls, and any requirements for your Exotel number type
- [ ] Call recording is not built. If you add it later, it needs clear notice and consent first
- [ ] The receptionist greeting always says the caller is speaking to an AI assistant (an owner
      cannot remove it; covered by tests). Confirm you hear it on your first real call
- [ ] WhatsApp: approved message templates and opt-in from each recipient
- [ ] `CALL_RETENTION_DAYS` matches your policy, and backup retention matches it too
- [ ] A privacy policy and terms exist for your customers
- [ ] Whether sending error reports to Sentry, or any cloud speech or language service, fits the above

## 11. Known limits of this deployment

- No web dashboard yet (no frontend). API and simulator only.
- One backend process. In-memory rate limiting is per process.
- Local language and speech models on CPU are slow. Hindi quality and tool-calling reliability depend on the model.
- No automatic certificate renewal. No automatic failover. A single server is a single point of failure.
- No live call transfer, outbound calls, DTMF input or call recording (see `03_TELEPHONY.md`).
- Exotel does not sign its requests, so protection relies on the secret in the URL plus an IP allow-list you must set.
- No platform administration area (Super Admin), audit-log module, email verification or password
  reset exist in the repository yet. People cannot recover a forgotten password.

## 12. Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| `backend` keeps restarting; logs say "Set a strong JWT_SECRET" | `JWT_SECRET` is empty, short, or the default. Set 32+ random characters in `.env`, then `docker compose -f docker-compose.prod.yml up -d` |
| `nginx` keeps restarting; logs say it cannot load the certificate | The certificate is missing or the domain differs. Check `deploy/certs/live/<DOMAIN>/fullchain.pem` exists and `DOMAIN` matches exactly |
| `nginx` stays in "waiting"/never starts | It starts only when the backend is healthy. Run `docker compose -f docker-compose.prod.yml logs backend` |
| `/health` says `degraded` | MongoDB is unreachable. Check `docker compose ... ps` and `logs mongodb`. If you changed `MONGO_PASSWORD` after the first start, the database still has the old one (section 4) |
| Compose says `set MONGO_PASSWORD` / `set DOMAIN` | A required value is empty in `.env` |
| Replies take many seconds | The language model is too heavy for the CPU. Try a smaller model, or a GPU/cloud option |
| Speech requests return 503 | Piper voices not downloaded (step 6) or the speech packages failed to load. See `logs backend` |
| First voice request is very slow | The speech-to-text model is downloading. Wait, it happens once |
| Many `429 Too many requests` | Rate limits. Login allows 10 per minute per address; Nginx allows a burst of 10 then about 30 per minute |
| `real_calls_enabled` is false | See `03_TELEPHONY.md`: provider, `WEBHOOK_SECRET` (24+ characters) and an https `BACKEND_URL` are all needed |
| Disk filling up | Large volumes: `docker system df`. Prune old backups, unused images (`docker image prune`), and check `CALL_RETENTION_DAYS` |

**Danger:** `docker compose -f docker-compose.prod.yml down -v` deletes every volume, including the
database. Never add `-v` unless you mean to erase everything.
