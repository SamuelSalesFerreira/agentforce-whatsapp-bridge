"""Minimal client for the Agentforce Agent API.

One Agent API session is kept per WhatsApp number, so the agent remembers the
conversation. The customer's number is sent as a session variable when the
session starts; it never comes from the customer's message.
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from dataclasses import dataclass

import httpx

log = logging.getLogger("agentforce")


class AgentforceError(RuntimeError):
    pass


@dataclass
class _Session:
    session_id: str
    last_used: float
    sequence: int = 0


class AgentforceClient:
    def __init__(
        self,
        instance_url: str,
        client_id: str,
        client_secret: str,
        agent_id: str,
        phone_variable: str = "customer_phone",
        session_idle_seconds: int = 30 * 60,
        timeout: float = 120.0,
        http: httpx.Client | None = None,
    ) -> None:
        self.instance_url = instance_url.rstrip("/")
        self.client_id = client_id
        self.client_secret = client_secret
        self.agent_id = agent_id
        self.phone_variable = phone_variable
        self.session_idle_seconds = session_idle_seconds
        self._http = http or httpx.Client(timeout=timeout)
        self._token: str | None = None
        self._api_url: str | None = None
        self._sessions: dict[str, _Session] = {}
        self._lock = threading.Lock()

    # --- auth -----------------------------------------------------------
    def _authenticate(self) -> None:
        resp = self._http.post(
            f"{self.instance_url}/services/oauth2/token",
            data={
                "grant_type": "client_credentials",
                "client_id": self.client_id,
                "client_secret": self.client_secret,
            },
        )
        if resp.status_code != 200:
            raise AgentforceError(f"Token request failed ({resp.status_code}): {resp.text}")
        body = resp.json()
        self._token = body["access_token"]
        self._api_url = body.get("api_instance_url", "https://api.salesforce.com").rstrip("/")
        log.info("Authenticated; Agent API endpoint %s", self._api_url)

    def _request(self, method: str, path: str, **kwargs) -> httpx.Response:
        if self._token is None:
            self._authenticate()
        for attempt in range(2):
            headers = {"Authorization": f"Bearer {self._token}", **kwargs.pop("headers", {})}
            resp = self._http.request(
                method, f"{self._api_url}/einstein/ai-agent/v1{path}", headers=headers, **kwargs
            )
            if resp.status_code == 401 and attempt == 0:
                self._authenticate()
                continue
            return resp
        return resp

    # --- sessions -------------------------------------------------------
    def _start_session(self, phone: str) -> _Session:
        payload = {
            "externalSessionKey": str(uuid.uuid4()),
            "instanceConfig": {"endpoint": self.instance_url},
            "streamingCapabilities": {"chunkTypes": ["Text"]},
            "bypassUser": True,
            "variables": [{"name": self.phone_variable, "type": "Text", "value": phone}],
        }
        resp = self._request("POST", f"/agents/{self.agent_id}/sessions", json=payload)
        if resp.status_code not in (200, 201):
            raise AgentforceError(f"Start session failed ({resp.status_code}): {resp.text}")
        session = _Session(session_id=resp.json()["sessionId"], last_used=time.time())
        log.info("Started session %s for ...%s", session.session_id, phone[-4:])
        return session

    def end_session(self, phone: str) -> None:
        with self._lock:
            session = self._sessions.pop(phone, None)
        if session:
            self._request(
                "DELETE",
                f"/sessions/{session.session_id}",
                headers={"x-session-end-reason": "UserRequest"},
            )

    def _get_session(self, phone: str) -> _Session:
        with self._lock:
            session = self._sessions.get(phone)
            if session and time.time() - session.last_used > self.session_idle_seconds:
                session = None
            if session is None:
                session = self._start_session(phone)
                self._sessions[phone] = session
            session.last_used = time.time()
            session.sequence += 1
            return session

    # --- messaging ------------------------------------------------------
    def send(self, phone: str, text: str) -> str:
        """Sends the customer's text to the agent and returns the agent's reply."""
        for attempt in range(2):
            session = self._get_session(phone)
            resp = self._request(
                "POST",
                f"/sessions/{session.session_id}/messages",
                json={"message": {"sequenceId": session.sequence, "type": "Text", "text": text}},
            )
            if resp.status_code == 200:
                return _extract_reply(resp.json())
            if resp.status_code in (404, 410) and attempt == 0:
                # Session expired on the server side: start a fresh one and retry once.
                with self._lock:
                    self._sessions.pop(phone, None)
                continue
            raise AgentforceError(f"Send message failed ({resp.status_code}): {resp.text}")
        raise AgentforceError("Send message failed after retry")


def _extract_reply(body: dict) -> str:
    parts = [
        m.get("message", "")
        for m in body.get("messages", [])
        if m.get("type") in ("Inform", "Text") and m.get("message")
    ]
    return "\n\n".join(parts).strip()
