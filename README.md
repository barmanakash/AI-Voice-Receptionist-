# AI Voice Receptionist

Multi-tenant SaaS that lets businesses configure an AI receptionist to answer customer
phone calls (Hindi and English), answer questions from their own documents, collect
customer details and book appointments.

## Status

Backend and deployment files are written. The web dashboard has only just started (sign-in, sign-up and an overview page; every other screen is a placeholder), and the real-telephony
and deployment pieces have not been run against real services. Do not treat this as production-ready.

See `docs/02_ROADMAP.md` for the state of every phase and the list of what is still missing.

| Doc | Contents |
|-----|----------|
| `docs/01_ARCHITECTURE.md` | Architecture and decisions |
| `docs/02_ROADMAP.md` | Phase-by-phase status and gaps |
| `docs/03_TELEPHONY.md` | Exotel setup, HTTPS tunnel for development, first-call checks |
| `docs/04_DEPLOYMENT.md` | Staging/production deployment, backups, monitoring, go-live checklist |

What you can use today: the REST API (interactive docs at `/docs` in development) and the browser
voice simulator at `/simulator`.

## Backend quick start (development)

Requirements: Python 3.12 recommended, MongoDB (local or Atlas), Ollama for the language model.

```
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
copy ..\.env.example ..\.env     # then edit values
pytest -q
uvicorn app.main:app --reload --port 8000
```

API docs: http://localhost:8000/docs  |  Health: http://localhost:8000/health  |  Simulator: http://localhost:8000/simulator

Local speech (needed for voice) is in `requirements-voice.txt`.

## Frontend quick start (development)

Requirements: Node.js 20 or newer. The backend must be running on port 8000.

```
cd frontend
copy .env.example .env.local
npm install
npm test
npm run typecheck
npm run dev
```

Open http://localhost:3000, create an account, and you land on the dashboard.
The browser never holds API tokens: the Next.js server keeps them in httpOnly cookies and forwards
requests to the backend (`BACKEND_URL` in `frontend/.env.local`).

## Deployment

Staging and production use `docker-compose.prod.yml` behind Nginx. Follow `docs/04_DEPLOYMENT.md`
step by step, on a staging server first. `docker-compose.yml` is for development databases only and
is optional.

## API overview (authentication and business setup)

All endpoints except `/auth/*` and `/health` need `Authorization: Bearer <access_token>`.
The organization always comes from the token, never from the request body.
Other modules (agent, knowledge base, appointments, leads, calls, analytics, telephony, notifications,
billing, voice) are listed in the generated docs at `/docs`.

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
- The greeting always includes an AI disclosure (English, Hindi or both). An owner-written welcome message cannot remove it.
- Anyone can register an organization: there is no email verification or password reset yet.

## Configuration

All settings come from environment variables. See `.env.example` (development) and
`deploy/production.env.example` / `deploy/staging.env.example`.
Never commit `.env` or real credentials. CI fails if a `.env` file is tracked.

## Structure

```
backend/    FastAPI app (app/core, app/modules, app/static) and tests
frontend/   Next.js dashboard (early start: sign-in, sign-up, shell, overview)
deploy/     Nginx template, backup and restore scripts, staging/production env templates
docs/       Architecture, roadmap, telephony, deployment
.github/    CI (tests, compose validation, image build)
```
