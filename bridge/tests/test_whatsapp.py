import hashlib
import hmac
import json

from whatsapp import parse_messages, valid_signature


def _sign(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def _payload(*messages: dict) -> dict:
    return {"entry": [{"changes": [{"value": {"messages": list(messages)}}]}]}


def test_valid_signature_accepts_correct_hmac():
    body = b'{"hello": "world"}'
    assert valid_signature(body, _sign(body, "secret"), "secret")


def test_valid_signature_rejects_wrong_secret_missing_or_malformed_header():
    body = b'{"hello": "world"}'
    assert not valid_signature(body, _sign(body, "other"), "secret")
    assert not valid_signature(body, None, "secret")
    assert not valid_signature(body, "md5=abc", "secret")


def test_valid_signature_rejects_tampered_body():
    body = b'{"amount": 1}'
    header = _sign(body, "secret")
    assert not valid_signature(b'{"amount": 9}', header, "secret")


def test_parse_messages_reads_text_and_other_types():
    payload = _payload(
        {"id": "m1", "from": "5511900000001", "type": "text", "text": {"body": "oi"}},
        {"id": "m2", "from": "5511900000002", "type": "audio", "audio": {"id": "a1"}},
    )
    msgs = parse_messages(json.loads(json.dumps(payload)))
    assert [(m.message_id, m.phone, m.type, m.text) for m in msgs] == [
        ("m1", "5511900000001", "text", "oi"),
        ("m2", "5511900000002", "audio", None),
    ]


def test_parse_messages_ignores_status_only_webhooks():
    payload = {"entry": [{"changes": [{"value": {"statuses": [{"id": "s1"}]}}]}]}
    assert parse_messages(payload) == []
