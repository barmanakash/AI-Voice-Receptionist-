# AI Voice Receptionist

Multi-tenant SaaS that lets businesses configure an AI receptionist to answer customer
phone calls (Hindi and English), answer questions from their own documents, collect
customer details and book appointments.

## Status

Work in progress, built in phases (see `docs/02_ROADMAP.md`).

- Phase 1: architecture (done) - `docs/01_ARCHITECTURE.md`
- Phase 2: project setup (backend done, frontend scaffold pending)
- Phase 3: authentication and multi-tenant foundation (backend written, tests included)
- Phase 4: business onboarding and receptionist configuration (backend done, tests included).
  The onboarding UI is not built yet because the frontend scaffold (Phase 2, item 4) is still pending.

Nothing here is production-ready yet.

## Backend quick start

Requirements: Python 3.12 recommended, MongoDB (local or Atlas).

```
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
copy ..\.env.example ..\.env     # then edit values
pytest -v
uvicorn app.main:app --reload --port 8000
```

API docs: http://localhost:8000/docs  |  Health: http://localhost:8000/health

## API overview (Phases 3 and 4)

All endpoints except `/auth/*` and `/health` need `Authorization: Bearer <access_token>`.
The organization always comes from the token, never from the request body.

| Area | Endpoints | Permission |
|------|-----------|------------|
| Auth | `POST /auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout`, `GET /auth/me` | public / signed in |
| Team | `GET/POST /organizations/members`, `GET /organizations/current` | `members:*`, `org:read` |
| Business | `GET /business`, `PUT /business/profile`, `/hours`, `/services`, `/languages`, `/booking-rules`, `GET /business/types` | `org:read` / `org:update` |
| Onboarding | `GET /business/onboarding`, `POST /business/onboarding/steps/{step}/skip` | `org:read` / `org:update` |
| Receptionist | `GET/POST/PUT /receptionist`, `GET /receptionist/greeting`, `GET /receptionist/presets`, `POST /receptionist/activate`, `/deactivate` | `receptionist:read` / `receptionist:manage` |

Behaviour worth knowing:

- A new business starts with every day closed and no services. Nothing is invented.
- The receptionist cannot be activated until the business has a category, open hours and services.
- The greeting always ends with an AI disclosure (English, Hindi or both). An owner-written welcome message cannot remove it.
- A receptionist can only use a language the business has enabled (or `auto`).
- Onboarding steps for the knowledge base, phone number and test call can be skipped until Phases 6, 7 and 11 exist.

## Configuration

All settings come from environment variables. See `.env.example`.
Never commit `.env` or real credentials.

## Structure

```
backend/   FastAPI app (app/core, app/modules) and tests
docs/      Architecture and roadmap
```
