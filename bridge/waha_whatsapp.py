from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass
from urllib.parse import quote

import httpx

from whatsapp import IncomingMessage

BOT_PREFIX = "🤖 "


@dataclass
class WahaMessage(IncomingMessage):
    chat_id: str = ""
    sender_id: str = ""


def valid_signature(raw_body: bytes, header: str | None, key: str) -> bool:
    if not header:
        return False
    expected = hmac.new(key.encode(), raw_body, hashlib.sha512).hexdigest()
    return hmac.compare_digest(expected, header)


def _digits(jid: str) -> str:
    return jid.split("@", 1)[0].split(":", 1)[0]


def parse_event(event: dict, self_chat: bool) -> WahaMessage | None:
    if event.get("event") not in ("message", "message.any"):
        return None
    p = event.get("payload") or {}
    sender, to = p.get("from", ""), p.get("to", "")
    if not p.get("id") or not sender or sender.endswith(("@g.us", "@newsletter", "@broadcast")):
        return None

    body = p.get("body") or ""
    if self_chat:
        me_info = event.get("me") or {}
        me = me_info.get("id", "")
        mine = {_digits(j) for j in (me, me_info.get("lid", "")) if j}
        own_chat = p.get("fromMe") and (to == sender or (_digits(sender) in mine and _digits(to) in mine))
        if not own_chat or body.startswith(BOT_PREFIX.strip()):
            return None
        sender = me or sender
        chat = to
    else:
        if p.get("fromMe"):
            return None
        chat = sender

    phone = _digits(sender) if sender.endswith("@c.us") else ""
    if p.get("hasMedia") or not body:
        return WahaMessage(p["id"], phone, "media", None, chat_id=chat, sender_id=sender)
    return WahaMessage(p["id"], phone, "text", body, chat_id=chat, sender_id=sender)


class WahaClient:
    def __init__(
        self,
        base_url: str,
        api_key: str = "",
        session: str = "default",
        timeout: float = 30.0,
        http: httpx.Client | None = None,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._session = session
        headers = {"X-Api-Key": api_key} if api_key else {}
        self._http = http or httpx.Client(timeout=timeout, headers=headers)

    def phone_for(self, jid: str) -> str:
        if jid.endswith("@c.us"):
            return _digits(jid)
        resp = self._http.get(f"{self._base}/api/{self._session}/lids/{quote(jid, safe='')}")
        resp.raise_for_status()
        data = resp.json()
        pn = data.get("pn") or data.get("phoneNumber") or ""
        return _digits(pn)

    def send_text(self, chat_id: str, body: str) -> None:
        resp = self._http.post(
            f"{self._base}/api/sendText",
            json={"session": self._session, "chatId": chat_id, "text": BOT_PREFIX + body},
        )
        resp.raise_for_status()
