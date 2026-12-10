"""Talk to the agent from the terminal, pretending to be a WhatsApp number.

Useful to test the Salesforce side before setting up Meta.
Usage:  python chat.py 5511900000001
"""

from __future__ import annotations

import sys

from agentforce import AgentforceClient
from config import agentforce_settings


def main() -> None:
    phone = sys.argv[1] if len(sys.argv) > 1 else "5511900000001"
    client = AgentforceClient(**agentforce_settings())
    print(f"Chatting as WhatsApp {phone}. Type 'sair' to quit.\n")
    try:
        while True:
            text = input("você> ").strip()
            if text.lower() in {"sair", "exit", "quit"}:
                break
            if text:
                print(f"agente> {client.send(phone, text)}\n")
    finally:
        client.end_session(phone)


if __name__ == "__main__":
    main()
