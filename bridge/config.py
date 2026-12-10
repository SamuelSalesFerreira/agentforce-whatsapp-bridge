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
