# AI Voice Receptionist - Phase 1: Architecture Analysis

Status: Phase 1 (repository inspection and architecture)
Date: 2026-12-12

## 1. Existing repository analysis

Inspected folder: AI_Projects/AI_Voice_Receptionist

| Item                         | Finding                  |
|------------------------------|--------------------------|
| Frontend framework           | None (folder was empty)  |
| Backend framework            | None                     |
| Existing voice functionality | None                     |
| Existing AI / RAG            | None                     |
| Database models              | None                     |
| Authentication               | None                     |
| Broken / incomplete features | N/A, greenfield project  |

Conclusion: this is a greenfield build. Nothing to preserve or migrate.

Reusable experience from the user's other projects (not code in this repo):
- Dental_Clinic: Next.js + Payload CMS, booking, RAG chatbot (RAG and booking patterns).
- AI video agent: Ollama + Kokoro voice (local LLM and TTS experience).

## 2. Recommended architecture

Monorepo layout:

```
AI_Voice_Receptionist/
  backend/            FastAPI app (Python 3.11)
    app/
      core/           settings, security, logging, db
      modules/        authentication, organizations, businesses, receptionist,
                      agents, voice, telephony, knowledge_base, appointments,
                      customers, leads, calls, analytics, notifications,
                      billing, integrations, audit_logs
    tests/
  frontend/           Next.js (App Router) + TypeScript + MUI
  infra/              nginx, docker, mongo init
  docs/
  docker-compose.yml
  .env.example
```

Decision: Next.js (App Router) instead of a React SPA. Reasons: one framework for
dashboard, onboarding and a future marketing site; route-level code splitting;
simple auth middleware. Backend stays a separate FastAPI service.

### Runtime flow of one call turn

Telephony provider -> audio gateway (WebSocket) -> normalize audio (PCM16 16 kHz mono)
-> VAD -> streaming STT -> conversation manager -> LangGraph agent
-> (RAG retrieval / business tools) -> streamed LLM tokens -> sentence chunker
-> streaming TTS -> audio out. Barge-in: VAD detecting caller speech during playback
cancels TTS and flushes the outbound buffer.

Latency strategy: do not wait for the full LLM answer. Chunk by sentence and start
TTS on the first sentence. Target first audio under 1.5 s on cloud providers.

### Provider abstractions (all swappable via env)

- STTProvider: stream(audio) -> partial/final transcripts
- TTSProvider: synthesize_stream(text, voice, lang) -> audio chunks
- LLMProvider: Ollama (dev), cloud adapter (prod)
- TelephonyProvider: webhook parse, signature verify, media stream, transfer, hangup
- NotificationProvider: email, WhatsApp

### Multi-tenancy

- Every tenant document carries organization_id.
- A single `get_current_org` dependency derives the org from the JWT membership
  and never from a client-supplied ID.
- Repository layer requires organization_id on every query (no unscoped finders).
- ChromaDB: one metadata filter on organization_id (plus document_id) on every query.

### Data stores

- MongoDB: tenants, users, calls, appointments, leads, etc.
- Redis: rate limiting, background job queue (ARQ), live-call pub/sub.
- ChromaDB: vectors.

## 3. Key technical decisions and open risks

1. STT for Hindi/Hinglish: Faster-Whisper works locally but streaming latency on CPU
   is poor; plan a cloud STT adapter for production. To be benchmarked in Phase 8.
2. TTS for Hindi: Piper has limited Hindi voices; evaluate cloud TTS. Phase 8.
3. Telephony: choose provider only after verifying current API, Indian number
   support and media-streaming availability (Phase 11). Browser simulator first.
4. Local LLM quality for Hindi tool calling on Ollama is variable. Choose the
   model in Phase 5 by testing tool-call reliability.
5. Compliance: Indian DPDP Act, TRAI telecom rules, call-recording consent,
   AI disclosure at call start. Legal review before production.

## 4. Dependency plan (to be pinned when installed)

Backend: fastapi, uvicorn, pydantic, pydantic-settings, motor, python-jose or
pyjwt, passlib/argon2, redis, arq, langchain, langgraph, chromadb,
python-multipart, pytest, pytest-asyncio, httpx.
Frontend: next, react, typescript, @mui/material, @tanstack/react-query, zustand,
react-hook-form, zod, recharts, lucide-react.
Versions get verified and documented at install time (Phase 2).
