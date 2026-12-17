"""Validated runtime settings. Reading .env never changes the process environment."""

import os
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True, hide_input_in_errors=True)

    app_env: str = Field(default="development", min_length=1)
    scoring_rubric_path: str | None = None
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    mode: Literal["offline", "replay", "live"] = "replay"
    llm_provider: Literal["groq", "nvidia", "httpx"] = "nvidia"
    nvidia_api_key: SecretStr = Field(default=SecretStr(""), repr=False, exclude=True)
    nvidia_model: str = Field(
        default="nvidia/nemotron-3.5-super-vl-120b-a12b",
        pattern=r"^nvidia/[a-zA-Z0-9._-]{1,100}$",
    )
    nvidia_base_url: Literal["https://integrate.api.nvidia.com/v1"] = (
        "https://integrate.api.nvidia.com/v1"
    )
    llm_temperature: float = Field(default=0.1, ge=0, le=1)
    llm_max_tokens: int = Field(default=1024, ge=1, le=131072)
    llm_max_attempts: int | None = Field(default=None, ge=1, le=10)
    llm_review_threshold: float = Field(default=0.65, ge=0, le=1)
    prompt_version: Literal["v1", "v2"] = "v2"
    workflow_reviewer_token: SecretStr = Field(default=SecretStr(""), repr=False, exclude=True)
    meta_verify_token: SecretStr = Field(default=SecretStr(""), repr=False, exclude=True)
    meta_app_secret: SecretStr = Field(default=SecretStr(""), repr=False, exclude=True)
    meta_instagram_account_id: str = ""
    whatsapp_enabled: bool = False
    whatsapp_verify_token: SecretStr = Field(default=SecretStr(""), repr=False, exclude=True)
    whatsapp_app_secret: SecretStr = Field(default=SecretStr(""), repr=False, exclude=True)
    whatsapp_phone_number_id: str = ""
    whatsapp_access_token: SecretStr = Field(default=SecretStr(""), repr=False, exclude=True)
    whatsapp_api_version: str = Field(default="v22.0", pattern=r"^v\d+\.\d+$")
    n8n_enabled: bool = False
    n8n_base_url: str = "http://127.0.0.1:5678"
    n8n_webhook_secret: SecretStr = Field(default=SecretStr(""), repr=False, exclude=True)
    n8n_connect_timeout_seconds: float = Field(default=5, gt=0, le=30)
    n8n_read_timeout_seconds: float = Field(default=240, gt=0, le=600)
    database_path: str = Field(default="relay.db", min_length=1)
    max_retry_attempts: int = Field(default=3, ge=1, le=10)
    llm_timeout_seconds: float = Field(default=30, gt=0, le=600)
    llm_model: str = Field(default="openai/gpt-oss-20b", min_length=1)
    groq_api_key: SecretStr = Field(default=SecretStr(""), repr=False, exclude=True)
    groq_model: str = Field(default="llama-3.3-70b-versatile", min_length=1, max_length=120)
    relay_api_key: SecretStr = Field(default=SecretStr(""), repr=False, exclude=True)
    relay_input_usd_per_m: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    relay_output_usd_per_m: float | None = Field(
        default=None, ge=0, allow_inf_nan=False
    )
    relay_endpoint: str = Field(
        default="http://127.0.0.1:11434/v1/chat/completions",
        repr=False,
        exclude=True,
    )
    delivery_mode: Literal["simulation", "smtp", "whatsapp", "live"] = "simulation"
    calendar_mode: Literal["simulation", "google"] = "simulation"
    email_enabled: bool = False
    allow_external_sends: bool = False
    business_timezone: str = Field(default="Asia/Kolkata", min_length=1)
    business_start_hour: int = Field(default=9, ge=0, le=23)
    business_end_hour: int = Field(default=18, ge=1, le=24)
    meeting_duration_minutes: int = Field(default=30, ge=10, le=240)
    meeting_buffer_minutes: int = Field(default=15, ge=0, le=120)
    minimum_booking_notice_hours: int = Field(default=2, ge=0, le=168)
    booking_horizon_days: int = Field(default=14, ge=1, le=90)
    followup_reminder_hours: int = Field(default=24, ge=1, le=168)
    max_followup_reminders: int = Field(default=1, ge=0, le=5)
    google_calendar_id: str = Field(default="primary", min_length=1)
    google_credentials_path: str | None = None
    google_token_path: str | None = None
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str | None = None
    smtp_password: SecretStr = Field(default=SecretStr(""), repr=False, exclude=True)
    smtp_from_email: str | None = None

    @field_validator("log_level", mode="before")
    @classmethod
    def normalize_level(cls, value: str) -> str:
        return value.upper()

    @field_validator("relay_input_usd_per_m", "relay_output_usd_per_m", mode="before")
    @classmethod
    def optional_price(cls, value: str | float | None) -> str | float | None:
        return None if value == "" else value


_ALIASES = {
    "mode": ("LLM_MODE", "RELAY_MODE"),
    "database_path": ("RELAY_DB", "DATABASE_PATH"),
    "prompt_version": ("PROMPT_VERSION", "RELAY_PROMPT"),
    "llm_model": ("RELAY_MODEL", "LLM_MODEL"),
    "max_retry_attempts": ("MAX_RETRY_ATTEMPTS", "MAX_RETRIES"),
    "llm_timeout_seconds": ("LLM_TIMEOUT_SECONDS", "LLM_TIMEOUT"),
}


def load_settings(env_file: Path = ROOT / ".env") -> Settings:
    """Process variables take priority over the file, including across aliases."""
    local = dotenv_values(env_file, encoding="utf-8-sig", interpolate=False)
    values: dict[str, str] = {}
    for field in Settings.model_fields:
        names = _ALIASES.get(field, (field.upper(),))
        for source in (os.environ, local):
            value = next((source[k] for k in names if source.get(k) is not None), None)
            if value is not None:
                values[field] = value
                break
    if "llm_provider" not in values and "mode" in values and (
        "RELAY_MODE" in os.environ or "RELAY_MODE" in local
    ) and "LLM_MODE" not in os.environ and "LLM_MODE" not in local:
        values["llm_provider"] = "httpx"
    return Settings.model_validate(values)
