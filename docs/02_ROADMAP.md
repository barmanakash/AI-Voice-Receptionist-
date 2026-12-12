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
