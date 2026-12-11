"""Settings loaded from environment variables (or a .env file next to this module)."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"))


def _required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise SystemExit(f"Missing environment variable {name}. See bridge/.env.example.")
    return value


def agentforce_settings() -> dict:
    return {
        "instance_url": _required("SF_INSTANCE_URL"),
        "client_id": _required("SF_CLIENT_ID"),
        "client_secret": _required("SF_CLIENT_SECRET"),
        "agent_id": _required("SF_AGENT_ID"),
        "phone_variable": os.getenv("SF_PHONE_VARIABLE", "customer_phone"),
    }


def whatsapp_settings() -> dict:
    return {
        "access_token": _required("WA_ACCESS_TOKEN"),
        "phone_number_id": _required("WA_PHONE_NUMBER_ID"),
        "verify_token": _required("WA_VERIFY_TOKEN"),
        "app_secret": _required("WA_APP_SECRET"),
    }


def whatsapp_provider() -> str:
    provider = os.getenv("WA_PROVIDER", "meta").strip().lower()
    if provider not in ("meta", "waha"):
        raise SystemExit(f"WA_PROVIDER must be 'meta' or 'waha', got {provider!r}.")
    return provider


def waha_settings() -> dict:
    return {
        "base_url": os.getenv("WAHA_URL", "http://localhost:3000").strip(),
        "api_key": os.getenv("WAHA_API_KEY", "").strip(),
        "session": os.getenv("WAHA_SESSION", "default").strip(),
        "hmac_key": _required("WAHA_HMAC_KEY"),
        # Talk to the agent in your own "Message yourself" chat (one phone is enough).
        "self_chat": os.getenv("WAHA_SELF_CHAT", "false").strip().lower() in ("1", "true", "yes"),
    }


def agent_provider() -> str:
    provider = os.getenv("AGENT_PROVIDER", "agentforce").strip().lower()
    if provider not in ("agentforce", "mock"):
        raise SystemExit(f"AGENT_PROVIDER must be 'agentforce' or 'mock', got {provider!r}.")
    return provider
