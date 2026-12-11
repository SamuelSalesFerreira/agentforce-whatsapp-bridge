import hashlib
import hmac
import importlib
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from test_app import ENV, FakeAgent, FakeSender

import waha_whatsapp
from mock_agent import MockAgent

ME = "5511900000009@c.us"


def _event(body="cadê meu pedido?", sender="5511900000001@c.us", to=ME, from_me=False, msg_id="m1", **extra):
    payload = {"id": msg_id, "from": sender, "to": to, "fromMe": from_me, "body": body, "hasMedia": False}
    payload.update(extra)
    return {"event": "message.any", "session": "default", "me": {"id": ME}, "payload": payload}


def _self(body="cadê meu pedido?", msg_id="s1"):
    return _event(body=body, sender=ME, to=ME, from_me=True, msg_id=msg_id)


def test_signature_is_hmac_sha512_of_raw_body():
    body = b'{"event":"message","session":"default","engine":"WEBJS"}'
    # Example from the WAHA docs
    header = (
        "208f8a55dde9e05519e898b10b89bf0d0b3b0fdf11fdbf09b6b90476301b98d8"
        "097c462b2b17a6ce93b6b47a136cf2e78a33a63f6752c2c1631777076153fa89"
    )
    assert waha_whatsapp.valid_signature(body, header, "my-secret-key")
    assert not waha_whatsapp.valid_signature(body, header, "other-key")
    assert not waha_whatsapp.valid_signature(body, None, "my-secret-key")


def test_normal_mode_answers_others_and_ignores_own_groups_and_channels():
    msg = waha_whatsapp.parse_event(_event(), self_chat=False)
    assert (msg.phone, msg.text, msg.chat_id) == ("5511900000001", "cadê meu pedido?", "5511900000001@c.us")
    assert waha_whatsapp.parse_event(_event(from_me=True), self_chat=False) is None
    assert waha_whatsapp.parse_event(_event(sender="123@g.us"), self_chat=False) is None
    assert waha_whatsapp.parse_event(_event(sender="1@newsletter"), self_chat=False) is None
    assert waha_whatsapp.parse_event({"event": "session.status"}, self_chat=False) is None


def test_self_chat_mode_only_answers_your_own_chat_and_never_itself():
    msg = waha_whatsapp.parse_event(_self(), self_chat=True)
    assert (msg.phone, msg.text, msg.chat_id) == ("5511900000009", "cadê meu pedido?", ME)
    # Messages from other people, or yours to other people, are left alone
    assert waha_whatsapp.parse_event(_event(), self_chat=True) is None
    assert waha_whatsapp.parse_event(_event(from_me=True, sender=ME, to="5511900000001@c.us"), self_chat=True) is None
    # WhatsApp may address your own chat with your @lid on one side
    mixed = _event(sender=ME, to="777@lid", from_me=True, msg_id="s2")
    mixed["me"]["lid"] = "777@lid"
    msg = waha_whatsapp.parse_event(mixed, self_chat=True)
    assert (msg.phone, msg.chat_id) == ("5511900000009", "777@lid")
    # The bot's own replies don't trigger a loop
    assert waha_whatsapp.parse_event(_self(body=waha_whatsapp.BOT_PREFIX + "oi"), self_chat=True) is None


def test_media_becomes_unsupported_type():
    msg = waha_whatsapp.parse_event(_event(body="", hasMedia=True), self_chat=False)
    assert msg.type == "media" and msg.text is None


def test_client_sends_prefixed_text_and_resolves_lid():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.raw_path.decode(), request.headers.get("x-api-key")))
        if request.method == "GET":
            return httpx.Response(200, json={"lid": "123@lid", "pn": "5511900000001@c.us"})
        calls.append(json.loads(request.content))
        return httpx.Response(201, json={"id": "x"})

    client = waha_whatsapp.WahaClient(
        "http://waha:3000/", "k", http=httpx.Client(transport=httpx.MockTransport(handler), headers={"X-Api-Key": "k"})
    )
    assert client.phone_for("123@lid") == "5511900000001"
    client.send_text("123@lid", "olá")
    assert calls[0] == ("GET", "/api/default/lids/123%40lid", "k")
    assert calls[2] == {"session": "default", "chatId": "123@lid", "text": waha_whatsapp.BOT_PREFIX + "olá"}


@pytest.fixture
def bridge(monkeypatch):
    env = {**ENV, "WA_PROVIDER": "waha", "WAHA_HMAC_KEY": "hmac-key", "WAHA_SELF_CHAT": "true"}
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    import app as app_module

    app_module = importlib.reload(app_module)
    app_module.agent = FakeAgent()
    app_module.sender = FakeSender()
    app_module._seen.clear()
    return app_module


def _post(client, event, key="hmac-key"):
    body = json.dumps(event).encode()
    sig = hmac.new(key.encode(), body, hashlib.sha512).hexdigest()
    return client.post("/waha/webhook", content=body, headers={"x-webhook-hmac": sig})


def test_waha_webhook_self_chat_round_trip(bridge):
    client = TestClient(bridge.app)
    assert _post(client, _self()).status_code == 200
    assert bridge.agent.received == [("5511900000009", "cadê meu pedido?")]
    assert bridge.sender.sent == [(ME, "reply to cadê meu pedido?")]


def test_waha_webhook_rejects_bad_signature_and_dedupes(bridge):
    client = TestClient(bridge.app)
    assert _post(client, _self(), key="wrong").status_code == 401
    _post(client, _self())
    _post(client, _self())
    assert len(bridge.agent.received) == 1


def test_mock_agent_mentions_the_message_and_phone():
    reply = MockAgent().send("5511900000009", "oi")
    assert "oi" in reply and "5511900000009" in reply
