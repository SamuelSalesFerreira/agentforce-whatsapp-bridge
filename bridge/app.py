"""WhatsApp webhook -> Agentforce Agent API -> WhatsApp reply.

WhatsApp providers (WA_PROVIDER): meta (default, official Cloud API) or waha (self-hosted, dev/demo).
Agent (AGENT_PROVIDER): agentforce (default) or mock (offline, no Salesforce calls).

Run:  uvicorn app:app --port 8000   (from the bridge/ folder)
"""

from __future__ import annotations

import json
import logging
from collections import OrderedDict

from fastapi import BackgroundTasks, FastAPI, Request, Response

import waha_whatsapp
from agentforce import AgentforceClient, AgentforceError
from config import (
    agent_provider,
    agentforce_settings,
    waha_settings,
    whatsapp_provider,
    whatsapp_settings,
)
from mock_agent import MockAgent
from whatsapp import IncomingMessage, WhatsAppSender, parse_messages, valid_signature

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("bridge")

PROVIDER = whatsapp_provider()
agent = MockAgent() if agent_provider() == "mock" else AgentforceClient(**agentforce_settings())
WA: dict = {}
WH: dict = {}
if PROVIDER == "waha":
    WH = waha_settings()
    sender = waha_whatsapp.WahaClient(WH["base_url"], WH["api_key"], WH["session"])
else:
    WA = whatsapp_settings()
    sender = WhatsAppSender(WA["access_token"], WA["phone_number_id"])

UNSUPPORTED = "Por enquanto eu só entendo mensagens de texto. Pode escrever sua dúvida?"
FAILURE = "Desculpe, não consegui responder agora. Tente novamente em alguns minutos."
# Agentforce blocks some messages (e.g. prompt injection) with a fixed English reply that the
# agent's locale doesn't change; customers here speak Portuguese.
PLATFORM_REFUSAL = "Sorry, I can't assist with that"
REFUSAL = "Desculpe, não posso ajudar com isso. Posso te ajudar com informações sobre os seus pedidos?"

# Meta may deliver the same webhook more than once; remember recent message ids.
_seen: OrderedDict[str, None] = OrderedDict()


def _already_seen(message_id: str) -> bool:
    if message_id in _seen:
        return True
    _seen[message_id] = None
    if len(_seen) > 1000:
        _seen.popitem(last=False)
    return False


app = FastAPI(title="Agentforce WhatsApp Bridge")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/webhook")
def verify(request: Request) -> Response:
    if PROVIDER != "meta":
        return Response(status_code=404)
    q = request.query_params
    if q.get("hub.mode") == "subscribe" and q.get("hub.verify_token") == WA["verify_token"]:
        return Response(content=q.get("hub.challenge", ""), media_type="text/plain")
    return Response(status_code=403)


@app.post("/webhook")
async def receive(request: Request, background: BackgroundTasks) -> Response:
    if PROVIDER != "meta":
        return Response(status_code=404)
    raw = await request.body()
    if not valid_signature(raw, request.headers.get("x-hub-signature-256"), WA["app_secret"]):
        log.warning("Rejected webhook with invalid signature")
        return Response(status_code=401)

    for msg in parse_messages(json.loads(raw)):
        if msg.message_id and not _already_seen(msg.message_id):
            background.add_task(handle, msg)
    # Answer Meta right away; the agent can take a few seconds.
    return Response(status_code=200)


@app.post("/waha/webhook")
async def receive_waha(request: Request, background: BackgroundTasks) -> Response:
    if PROVIDER != "waha":
        return Response(status_code=404)
    raw = await request.body()
    if not waha_whatsapp.valid_signature(raw, request.headers.get("x-webhook-hmac"), WH["hmac_key"]):
        log.warning("Rejected WAHA webhook with invalid signature")
        return Response(status_code=401)

    event = json.loads(raw)
    msg = waha_whatsapp.parse_event(event, WH["self_chat"])
    if msg and not _already_seen(msg.message_id):
        background.add_task(handle_waha, msg)
    return Response(status_code=200)


def handle_waha(msg: waha_whatsapp.WahaMessage) -> None:
    if not msg.phone:
        msg.phone = sender.phone_for(msg.sender_id)
    if not msg.phone:
        log.warning("Could not resolve a phone number for %s", msg.sender_id)
        return
    handle(msg, reply_to=msg.chat_id)


def handle(msg: IncomingMessage, reply_to: str | None = None) -> None:
    to = reply_to or msg.phone
    if msg.type != "text" or not msg.text:
        sender.send_text(to, UNSUPPORTED)
        return
    try:
        reply = agent.send(msg.phone, msg.text) or FAILURE
        if reply.startswith(PLATFORM_REFUSAL):
            reply = REFUSAL
    except AgentforceError:
        log.exception("Agent API error")
        reply = FAILURE
    sender.send_text(to, reply)
