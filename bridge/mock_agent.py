"""Offline stand-in for the Agentforce agent (AGENT_PROVIDER=mock).

Lets you test the WhatsApp side end to end without a Salesforce org or Agentforce usage.
"""

from __future__ import annotations


class MockAgent:
    def send(self, phone: str, text: str) -> str:
        return (
            "[modo simulado] Recebi sua mensagem: "
            f"\"{text}\". Com AGENT_PROVIDER=agentforce, o agente da Salesforce responderia "
            f"aqui usando o número {phone} para buscar os seus pedidos."
        )
