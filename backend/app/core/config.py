"""Centralized settings. All configuration comes from environment variables.

Purpose: single source of truth for config; no secrets in source code.
"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

INSECURE_DEFAULT_JWT_SECRET = "change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"), extra="ignore"
    )

    app_env: str = "development"  # development | staging | production
    frontend_url: str = "http://localhost:3000"
    backend_url: str = "http://localhost:8000"
    # Optional error monitoring (Phase 15). Empty = off. See app/core/monitoring.py.
    sentry_dsn: str = ""

    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db_name: str = "ai_voice_receptionist"
    redis_url: str = "redis://localhost:6379/0"
    chroma_host: str = "localhost"
    chroma_port: int = 8001

    jwt_secret: str = INSECURE_DEFAULT_JWT_SECRET
    jwt_algorithm: str = "HS256"
    jwt_access_ttl_minutes: int = 15
    jwt_refresh_ttl_days: int = 14

    ollama_base_url: str = "http://localhost:11434"
    llm_model: str = "qwen2.5:7b"
    embedding_model: str = "nomic-embed-text"
    llm_provider: str = "ollama"  # only "ollama" for now; cloud adapters come later
    llm_timeout_seconds: int = 60

    # Knowledge base (Phase 6)
    chroma_path: str = "chroma_data"
    knowledge_max_file_mb: int = 10
    knowledge_max_documents: int = 50
    knowledge_max_distance: float = 0.6  # cosine distance; tune for the embedding model

    # AI agent limits (Phase 5)
    agent_max_tool_iterations: int = 6  # model<->tool round trips allowed per caller turn
    agent_history_messages: int = 20  # most recent transcript messages sent to the model
    agent_max_session_turns: int = 60  # caller turns per test session
    agent_test_session_ttl_days: int = 7  # test conversations are deleted after this
    call_retention_days: int = 90  # call records and transcripts are deleted after this

    stt_provider: str = "faster_whisper"
    stt_model: str = "small"
    piper_voice_dir: str = "models/piper"
    piper_voice_en: str = "en_US-lessac-medium"
    piper_voice_hi: str = "hi_IN-pratham-medium"
    tts_provider: str = "piper"
    telephony_provider: str = "simulator"

    # Telephony (Phase 11). Real calls stay disabled until all of these are set.
    webhook_secret: str = ""  # 24+ random characters; part of the provider's callback URL
    exotel_numbers: str = ""  # comma-separated ExoPhones this platform owns (businesses pick from these)
    telephony_sample_rate: int = 16000  # 8000 | 16000 | 24000
    call_silence_prompt_seconds: int = 10  # silence before "Are you still there?"
    call_vad_threshold: float = 0.03  # speech level (0-1 of full scale); tune on real calls

    # Notifications (Phase 12). "console" logs instead of sending.
    email_provider: str = "console"  # console | smtp
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    whatsapp_provider: str = "none"  # none | console | meta
    whatsapp_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_api_version: str = ""
    whatsapp_template: str = ""
    whatsapp_template_language: str = "en"
    reminder_hours: int = 24
    notification_poll_seconds: int = 20

    # Billing (Phase 13). Plan limits are placeholders: set your own. Prices live in Razorpay.
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""
    razorpay_plan_starter: str = ""
    razorpay_plan_growth: str = ""
    razorpay_plan_business: str = ""
    trial_days: int = 14
    trial_minutes: int = 30
    starter_minutes: int = 200
    growth_minutes: int = 1000
    business_minutes: int = 3000

    # Request limits (Phase 14)
    rate_limit_enabled: bool = True
    auth_rate_limit_per_minute: int = 10
    rate_limit_per_minute: int = 300
    max_request_mb: int = 12

    @property
    def is_hardened(self) -> bool:
        """Staging is held to the same rules as production (hidden API docs, strong secrets)."""
        return self.app_env in ("production", "staging")


@lru_cache
def get_settings() -> Settings:
    return Settings()
