# Telephony (Phase 11): Exotel

Status: written against Exotel's documentation; **not yet tested with a live account**.

## What you need
- A KYC-verified Exotel account and an ExoPhone (virtual number).
- The Voicebot applet. If it is missing from your account, ask Exotel support to enable it.
- A public HTTPS address for the backend. For development, use a tunnel such as
  `ngrok http 8000`. The tunnel exposes the whole API, so set a strong `JWT_SECRET` first.
- The speech packages and voice models (`requirements-voice.txt`), Ollama and MongoDB.

## Settings (.env)
    TELEPHONY_PROVIDER=exotel
    BACKEND_URL=https://your-public-address
    WEBHOOK_SECRET=<24+ random characters>
    EXOTEL_NUMBERS=+91XXXXXXXXXX
    TELEPHONY_SAMPLE_RATE=16000

Generate a secret with `python -c "import secrets; print(secrets.token_urlsafe(32))"`.

## Connect a number
1. In Exotel, create a call flow with a **Voicebot** applet.
2. Set its URL to `https://your-public-address/telephony/exotel/<WEBHOOK_SECRET>/resolve`.
3. Assign the flow to your ExoPhone. Leave **Record** off unless callers have been told and consented.
4. In the app, activate the receptionist and call `POST /phone-numbers` with the ExoPhone.
5. `GET /telephony/status` should show `real_calls_enabled: true`.

## Security
- The callback secret is part of the URL, so keep it out of screenshots and shared logs
  (web server access logs include it).
- Exotel does not sign requests. Ask Exotel for its outbound IP ranges and allow only those.
- Each audio stream uses a single-use token that expires after two minutes.

## Check on the first real call
- The receptionist is audible (the media frame fields we send are accepted).
- The sample rate matches: distorted or slow audio means `?sample-rate=` was not applied;
  try `TELEPHONY_SAMPLE_RATE=8000`.
- Interrupting stops playback. Tune `CALL_VAD_THRESHOLD` for noise or echo.
- The dialled number (`To`) matches `EXOTEL_NUMBERS` after normalization.
- The delay between the caller finishing and the reply starting is acceptable.

## Not built yet
Live transfer to staff, outbound calls, DTMF input, call recording and streaming
speech recognition.

Before production, review Indian telecom, consent and data protection requirements.
