"""Talk to the agent from the terminal, pretending to be a WhatsApp number.

Useful to test the Salesforce side before setting up Meta.
Usage:  python chat.py 5511900000001
"""

from __future__ import annotations

import sys

from agentforce import AgentforceClient, AgentforceError
from config import agentforce_settings


def main() -> int:
    phone = sys.argv[1] if len(sys.argv) > 1 else "5511900000001"
    client = AgentforceClient(**agentforce_settings())
    print(f"Chatting as WhatsApp {phone}. Type 'sair' to quit.\n")
    try:
        while True:
            try:
                text = input("você> ").strip()
            except EOFError:
                break
            if text.lower() in {"sair", "exit", "quit"}:
                break
            if text:
                print(f"agente> {client.send(phone, text)}\n")
    except AgentforceError as exc:
        print(f"\nError talking to Agentforce: {exc}", file=sys.stderr)
        if "invalid_client" in str(exc):
            print(
                "Check SF_CLIENT_ID / SF_CLIENT_SECRET in bridge/.env (see README, step 3).",
                file=sys.stderr,
            )
        return 1
    finally:
        try:
            client.end_session(phone)
        except AgentforceError:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
