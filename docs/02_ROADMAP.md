# Roadmap and implementation order

Each phase must be built, run and tested before starting the next.

| Phase | Scope                                              | Exit check                                   |
|-------|----------------------------------------------------|----------------------------------------------|
| 1     | Repo inspection, architecture (this doc set)       | Docs reviewed                                |
| 2     | Project setup: settings, health endpoint, Docker   | `GET /health` returns ok; compose up works   |
| 3     | Auth + multi-tenant foundation                     | Register/login; isolation tests pass         |
| 4     | Onboarding + receptionist configuration            | Owner completes onboarding (backend done; UI waits for frontend scaffold) |
| 5     | LangGraph agent + business tools                   | Agent tool tests pass                        |
| 6     | Knowledge base + RAG                               | Upload, retrieve with tenant filter          |
| 7     | Browser voice simulator                            | Talk to receptionist in browser              |
| 8     | STT/TTS adapters                                   | Hindi + English round trip                   |
| 9     | Appointments + CRM                                 | Verified bookings, no double booking         |
| 10    | Call history + analytics                           | Dashboard shows real records                 |
| 11    | Real telephony provider                            | Test call from a real number                 |
| 12    | Notifications                                      | Email/WhatsApp confirmations                 |
| 13    | Billing                                            | Subscription lifecycle with verified webhook |
| 14    | Security hardening + test suite                    | All tests pass                               |
| 15    | Deployment + docs                                  | Production guide validated                   |

## Phase 2 order of work (next)

1. Backend settings, logging, FastAPI app with /health  (done in this milestone)
2. Install and run backend locally
3. Docker Compose with MongoDB, Redis, ChromaDB
4. Frontend scaffold (Next.js + MUI + TS)
5. Nginx reverse proxy and CI basics

## Phase 10 status (call history + analytics)

Done (backend, covered by `backend/tests/test_calls.py`):
- `GET /calls` with filters (status, intent, language, escalated, phone, date range in the
  business timezone, text search over phone/summary/transcript) and pagination (`limit`,
  `offset`, total in the `X-Total-Count` header). `GET /calls/{id}`, `POST /calls/{id}/summary`.
- `GET /analytics/overview`: totals, duration statistics, status/intent/language counts,
  escalations, zero-filled calls per day, appointments and leads in the period.
- Call records are deleted after `CALL_RETENTION_DAYS` (TTL index on `calls.expires_at`).

Not done / limits:
- No dashboard UI yet: the frontend scaffold (Phase 2 step 4) does not exist, so the exit check
  "dashboard shows real records" is met at API level only.
- All calls are `channel=simulator`. `missed_calls` is `null` until real telephony (Phase 11);
  "abandoned" means a call never ended and silent for 30+ minutes.
- Analytics read up to 10,000 calls per request and report `truncated: true` beyond that.
  Move to MongoDB aggregation if a tenant approaches that volume.
- Live-call monitoring page, call CSV export and sentiment are not built.
