"""WhatsApp Cloud API helpers: signature check, payload parsing and sending."""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass

import httpx

GRAPH_URL = "https://graph.facebook.com/v26.0"


@dataclass
class IncomingMessage:
    message_id: str
    phone: str  # wa_id: digits with country code, e.g. 5511987654321
    type: str
    text: str | None


def valid_signature(raw_body: bytes, header: str | None, app_secret: str) -> bool:
    """Checks X-Hub-Signature-256 against the raw request body."""
    if not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(app_secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256="))


def parse_messages(payload: dict) -> list[IncomingMessage]:
    messages: list[IncomingMessage] = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            for msg in value.get("messages", []):
                text = msg.get("text", {}).get("body") if msg.get("type") == "text" else None
                messages.append(
                    IncomingMessage(
                        message_id=msg.get("id", ""),
                        phone=msg.get("from", ""),
                        type=msg.get("type", "unknown"),
                        text=text,
                    )
                )
    return messages


class WhatsAppSender:
    def __init__(self, access_token: str, phone_number_id: str, timeout: float = 30.0) -> None:
        self._url = f"{GRAPH_URL}/{phone_number_id}/messages"
        self._http = httpx.Client(
            timeout=timeout, headers={"Authorization": f"Bearer {access_token}"}
        )

    def send_text(self, to: str, body: str) -> None:
        resp = self._http.post(
            self._url,
            json={
                "messaging_product": "whatsapp",
                "to": to,
                "type": "text",
                "text": {"body": body[:4096]},
            },
        )
        resp.raise_for_status()
