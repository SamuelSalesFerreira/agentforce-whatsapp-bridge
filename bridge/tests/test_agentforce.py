import json

import httpx
import pytest

from agentforce import AgentforceClient, AgentforceError


class FakeAgentApi:
    """Minimal stand-in for the Salesforce token endpoint and the Agent API."""

    def __init__(self):
        self.calls: list[tuple[str, str, dict | None]] = []
        self.sessions = 0
        self.expire_next_message = False

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = None
        if request.content and request.headers.get("content-type", "").startswith("application/json"):
            body = json.loads(request.content)
        self.calls.append((request.method, request.url.path, body))
        path = request.url.path

        if path == "/services/oauth2/token":
            return httpx.Response(200, json={"access_token": "t", "api_instance_url": "https://api.test"})
        if path.endswith("/sessions") and request.method == "POST":
            self.sessions += 1
            return httpx.Response(200, json={"sessionId": f"s{self.sessions}"})
        if path.endswith("/messages"):
            if self.expire_next_message:
                self.expire_next_message = False
                return httpx.Response(404, json={"message": "session expired"})
            text = body["message"]["text"]
            return httpx.Response(200, json={"messages": [{"type": "Inform", "message": f"echo: {text}"}]})
        if request.method == "DELETE":
            return httpx.Response(204)
        return httpx.Response(500)


@pytest.fixture
def api():
    return FakeAgentApi()


@pytest.fixture
def client(api):
    return AgentforceClient(
        instance_url="https://org.test",
        client_id="id",
        client_secret="secret",
        agent_id="0Xx000",
        http=httpx.Client(transport=httpx.MockTransport(api)),
    )


def test_start_session_sends_phone_as_session_variable(client, api):
    assert client.send("5511900000001", "oi") == "echo: oi"
    start = next(body for method, path, body in api.calls if path.endswith("/sessions"))
    assert start["variables"] == [{"name": "customer_phone", "type": "Text", "value": "5511900000001"}]
    assert start["bypassUser"] is True


def test_one_session_per_phone_and_increasing_sequence(client, api):
    client.send("5511900000001", "a")
    client.send("5511900000001", "b")
    client.send("5511900000002", "c")
    assert api.sessions == 2
    seq = [body["message"]["sequenceId"] for _, path, body in api.calls if path.endswith("/messages")]
    assert seq == [1, 2, 1]


def test_expired_session_is_recreated_once(client, api):
    client.send("5511900000001", "a")
    api.expire_next_message = True
    assert client.send("5511900000001", "b") == "echo: b"
    assert api.sessions == 2


def test_token_failure_raises(api):
    def deny(request):
        return httpx.Response(400, json={"error": "invalid_client"})

    http = httpx.Client(transport=httpx.MockTransport(deny))
    c = AgentforceClient("https://org.test", "id", "bad", "0Xx000", http=http)
    with pytest.raises(AgentforceError):
        c.send("5511900000001", "oi")


def test_end_session_deletes_server_session(client, api):
    client.send("5511900000001", "oi")
    client.end_session("5511900000001")
    assert any(method == "DELETE" for method, _, _ in api.calls)
