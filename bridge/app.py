"""WhatsApp webhook -> Agentforce Agent API -> WhatsApp reply.

Run:  uvicorn app:app --port 8000   (from the bridge/ folder)
"""

from __future__ import annotations

import json
import logging
from collections import OrderedDict

from fastapi import BackgroundTasks, FastAPI, Request, Response

from agentforce import AgentforceClient, AgentforceError
from config import agentforce_settings, whatsapp_settings
from whatsapp import IncomingMessage, WhatsAppSender, parse_messages, valid_signature

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("bridge")

WA = whatsapp_settings()
agent = AgentforceClient(**agentforce_settings())
sender = WhatsAppSender(WA["access_token"], WA["phone_number_id"])

UNSUPPORTED = "Por enquanto eu só entendo mensagens de texto. Pode escrever sua dúvida?"
FAILURE = "Desculpe, não consegui responder agora. Tente novamente em alguns minutos."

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
    q = request.query_params
    if q.get("hub.mode") == "subscribe" and q.get("hub.verify_token") == WA["verify_token"]:
        return Response(content=q.get("hub.challenge", ""), media_type="text/plain")
    return Response(status_code=403)


@app.post("/webhook")
async def receive(request: Request, background: BackgroundTasks) -> Response:
    raw = await request.body()
    if not valid_signature(raw, request.headers.get("x-hub-signature-256"), WA["app_secret"]):
        log.warning("Rejected webhook with invalid signature")
        return Response(status_code=401)

    for msg in parse_messages(json.loads(raw)):
        if msg.message_id and not _already_seen(msg.message_id):
            background.add_task(handle, msg)
    # Answer Meta right away; the agent can take a few seconds.
    return Response(status_code=200)


def handle(msg: IncomingMessage) -> None:
    if msg.type != "text" or not msg.text:
        sender.send_text(msg.phone, UNSUPPORTED)
        return
    try:
        reply = agent.send(msg.phone, msg.text) or FAILURE
    except AgentforceError:
        log.exception("Agent API error")
        reply = FAILURE
    sender.send_text(msg.phone, reply)
