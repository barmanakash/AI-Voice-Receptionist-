# Roadmap and implementation status

Each phase must be built, run and tested before starting the next.

Status below is based on what is in the repository (files, tests, and the notes in
`03_TELEPHONY.md` and `04_DEPLOYMENT.md`). "Code present" means the module and routes exist; it does
not mean they have been run against real services. Run `pytest -q` in `backend/` to confirm tests.

| Phase | Scope | State |
|-------|-------|-------|
| 1  | Repo inspection, architecture | Done (`01_ARCHITECTURE.md`) |
| 2  | Project setup, settings, health, Docker, CI | Backend, dev compose, prod compose and CI exist. Frontend started: sign-in, sign-up, dashboard shell and overview page written (not yet run) |
| 3  | Auth + multi-tenant foundation | Done in backend with tests. **No email verification or password reset** |
| 4  | Onboarding + receptionist configuration | Backend done with tests. **No onboarding UI** |
| 5  | LangGraph agent + business tools | Code present (`modules/agents`), tests in `test_agent.py` |
| 6  | Knowledge base + RAG | Code present (`modules/knowledge_base`). No dedicated test file found |
| 7  | Browser voice simulator | Code present (`static/simulator.html`, served at `/simulator`) |
| 8  | STT/TTS adapters | Code present (`modules/voice`, `requirements-voice.txt`). No dedicated test file found. Hindi quality and reply delay unmeasured |
| 9  | Appointments + CRM | Appointments and leads present, tests in `test_booking.py`. Leads and customers (list, search, edit, CSV export) are in `modules/leads` |
| 10 | Call history + analytics | Done at API level, tests in `test_calls.py` (details below). No dashboard UI |
| 11 | Real telephony provider | Exotel adapter, audio and runner with tests. **Never tested with a live account** (`03_TELEPHONY.md`) |
| 12 | Notifications | Code present, console email tested in `test_security.py`. Real SMTP and WhatsApp not tested live |
| 13 | Billing | Code present, Razorpay webhook signature tested in `test_security.py`. No live Razorpay test |
| 14 | Security hardening + tests | Rate limiting, headers, monitoring, tests present. Rate limiting is in memory, one process |
| 15 | Deployment + docs | Written (`04_DEPLOYMENT.md`, `deploy/`, `docker-compose.prod.yml`, CI). **Not yet run on a real server** |

## What the master prompt asks for that does not exist yet

- Most of the web dashboard (`frontend/` has only sign-in, sign-up, the shell and an overview page): onboarding, receptionist settings, live calls,
  call history, appointments, customers, leads, knowledge base, phone numbers, analytics, team,
  billing, settings. This also means no frontend Dockerfile or image.
- Super Admin area (platform organizations, subscriptions, usage, system health).
- `audit_logs` module (only request lines in the server log exist) and `integrations` module.
- Email verification, forgot password and password reset.
- CSV export of call history (leads and customers export already exists).
- Live-call monitoring page, live transfer to staff, outbound calls, DTMF, call recording.
- Cloud STT/TTS/LLM adapters (local models only).

Definition-of-done items 12 ("dashboard displays actual database records") and 15 ("real telephony
connected and tested") are therefore **not met yet**.

## Phase 10 status (call history + analytics)

Done (backend, covered by `backend/tests/test_calls.py`):
- `GET /calls` with filters (status, intent, language, escalated, phone, date range in the
  business timezone, text search over phone/summary/transcript) and pagination (`limit`,
  `offset`, total in the `X-Total-Count` header). `GET /calls/{id}`, `POST /calls/{id}/summary`.
- `GET /analytics/overview`: totals, duration statistics, status/intent/language counts,
  escalations, zero-filled calls per day, appointments and leads in the period.
- Call records are deleted after `CALL_RETENTION_DAYS` (TTL index on `calls.expires_at`).

Not done / limits:
- No dashboard UI yet: the frontend scaffold does not exist, so the exit check
  "dashboard shows real records" is met at API level only.
- All calls are `channel=simulator` until real telephony is tested. `missed_calls` is `null`;
  "abandoned" means a call never ended and silent for 30+ minutes.
- Analytics read up to 10,000 calls per request and report `truncated: true` beyond that.
  Move to MongoDB aggregation if a tenant approaches that volume.
- Live-call monitoring page, call CSV export and sentiment are not built.
