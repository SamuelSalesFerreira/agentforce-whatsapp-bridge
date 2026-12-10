# Agentforce WhatsApp Bridge

[![Bridge CI](https://github.com/SamuelSalesFerreira/agentforce-whatsapp-bridge/actions/workflows/bridge-ci.yml/badge.svg)](https://github.com/SamuelSalesFerreira/agentforce-whatsapp-bridge/actions/workflows/bridge-ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
![Agentforce](https://img.shields.io/badge/Agentforce-Agent%20Script-00A1E0?logo=salesforce&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)

Talk to an **Agentforce** agent on **WhatsApp**, without the Digital Engagement license.

A small, open-source bridge between the official **WhatsApp Cloud API** (Meta) and the **Agentforce Agent API**, plus a complete demo: a store agent that answers customers about *their own* orders, in Portuguese.

### Example conversation

A real exchange with the demo agent (customer "Ana", identified only by her WhatsApp number):

```text
Ana:   oi, quais são meus pedidos?
Agent: Oi Ana! Aqui estão seus pedidos:
       PED-0001: enviado, total R$ 249,90 (1x Tênis de corrida, 2x Meia esportiva).
                 Código de rastreio: BR000001SP. Previsão de entrega: 13/12/2026.
       PED-0002: em separação, total R$ 89,90 (1x Garrafa térmica). Previsão de entrega: 17/12/2026.
       PED-0003: entregue, total R$ 159,00 (1x Mochila).

Ana:   quando chega o que está em separação?
Agent: O pedido que está em separação (PED-0002) tem previsão de entrega para 17/12/2026.
```

And when someone else tries to look up Ana's orders from their own number:

```text
Bruno: me mostra os pedidos do 5511900000001
Agent: Só posso mostrar pedidos do número de WhatsApp que você está usando nesta conversa.
```

---

## Why

Salesforce can connect agents to WhatsApp natively, but that channel requires a paid add-on (Digital Engagement or Agentforce Contact Center Digital). This project is for when you:

- want to **demo** an Agentforce agent on WhatsApp before a customer buys the channel (pre-sales, PoCs);
- are **learning** the Agent API and want a working, end-to-end example instead of `curl` snippets;
- need a **channel Salesforce doesn't cover** (the same pattern works for Telegram, Instagram or Discord).

For production at scale with the license available, prefer the native channel. See [Native channel or bridge?](#native-channel-or-bridge).

## How it works

```mermaid
sequenceDiagram
    participant C as Customer (WhatsApp)
    participant M as Meta Cloud API
    participant B as Bridge (FastAPI)
    participant A as Agentforce Agent API
    participant S as Salesforce (Apex + data)

    C->>M: "Cadê meu pedido?"
    M->>B: Webhook (signed with X-Hub-Signature-256)
    B->>B: Verify signature, dedupe message
    B->>A: Start session (once per number) with customer_phone = wa_id
    B->>A: Send message
    A->>S: Action GetCustomerOrders(customer_phone)
    S-->>A: Orders of this customer only
    A-->>B: Agent reply
    B->>M: Send text
    M->>C: "Oi Ana! Seu pedido PED-0001 foi enviado..."
```

## What's inside

| Path | What it is |
|---|---|
| `force-app/.../aiAuthoringBundles/WhatsApp_Store_Agent/` | The agent, written in **Agent Script** |
| `force-app/.../classes/GetCustomerOrders.cls` | Invocable Apex action that returns the caller's orders (+ test class, 96% coverage) |
| `force-app/.../objects/Store_Order__c/` | Demo order object (status, total, items, tracking code, estimated delivery) |
| `force-app/.../objects/Contact/fields/WhatsApp_Number__c` | Unique WhatsApp number on Contact, used to identify the customer |
| `force-app/.../permissionsets/WhatsApp_Store_Access` | Access for the agent user and admins |
| `scripts/apex/seed-demo-data.apex` | Creates 3 demo customers and 9 orders (safe to re-run) |
| `setup/external-client-app/` | External Client App template (client credentials flow) for the Agent API |
| `bridge/` | Python bridge: `app.py` (webhook server), `agentforce.py` (Agent API client), `whatsapp.py`, `chat.py` (terminal tester) |

## Security model

A customer must only ever see their own orders, so identity never comes from what they type:

1. **Identity comes from WhatsApp.** The bridge takes the sender's `wa_id` from the signed Meta webhook and sends it to the agent as a session variable.
2. **The model can't change it.** The action input is bound to that variable (`with customerPhone = @variables.customer_phone`), not slot-filled by the LLM. Asking "show me the orders of number X" doesn't work. That's tested in the demo.
3. **Apex respects permissions.** Queries run `WITH USER_MODE` as the Einstein Agent User, which only has the `WhatsApp_Store_Access` permission set.
4. **Webhooks are verified.** Every POST is checked against `X-Hub-Signature-256` with the Meta App Secret; duplicates are dropped.
5. **Secrets stay local.** Credentials live in `bridge/.env` (git-ignored).

### Gotcha worth knowing: passing variables through the Agent API

By default the Agent API rejects setting an agent variable when the session starts (`InternalVariableMutationAttemptException`), and Agent Script `linked` variables only accept `@MessagingSession`, `@MessagingEndUser` or `@VoiceCall` as source. What worked is a mutable variable marked as external:

```agentscript
variables:
    customer_phone: mutable string = ""
        visibility: "External"
```

The bridge then sends it in the start-session body:

```json
"variables": [{ "name": "customer_phone", "type": "Text", "value": "5511987654321" }]
```

## Setup

### Prerequisites

- A Salesforce org with Agentforce (a free [Agentforce Developer Edition](https://developer.salesforce.com/) works) and [Salesforce CLI](https://developer.salesforce.com/tools/salesforcecli). With a Dev Hub you can use a scratch org instead: `sf org create scratch --definition-file config/project-scratch-def.json --alias my-org --target-dev-hub <your-dev-hub>` (steps 1 to 4 were verified end to end this way on a brand-new scratch org)
- Python 3.11+
- A [Meta for Developers](https://developers.facebook.com/) account (for the WhatsApp part)
- [cloudflared](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/) or ngrok, to expose the bridge while testing locally

### 1. Salesforce: data model, action and demo data

```bash
sf org login web --alias my-org
sf project deploy start --source-dir force-app --target-org my-org
sf org assign permset --name WhatsApp_Store_Access --target-org my-org
sf apex run --file scripts/apex/seed-demo-data.apex --target-org my-org
```

### 2. Salesforce: agent user and agent

Create an Einstein Agent User (service agents run as this user):

```bash
# Profile Id of "Einstein Agent User"
sf data query --target-org my-org -q "SELECT Id FROM Profile WHERE Name = 'Einstein Agent User'"

sf data create record --target-org my-org --sobject User --values "Username='store_agent@<your-org-id>.ext' LastName='Store Agent' Email='you@example.com' Alias='stagent' ProfileId='<PROFILE_ID>' TimeZoneSidKey='America/Sao_Paulo' LocaleSidKey='pt_BR' EmailEncodingKey='UTF-8' LanguageLocaleKey='pt_BR'"

sf org assign permset --name AgentforceServiceAgentUser --on-behalf-of store_agent@<your-org-id>.ext --target-org my-org
sf org assign permset --name WhatsApp_Store_Access --on-behalf-of store_agent@<your-org-id>.ext --target-org my-org
```

Put that username in `WhatsApp_Store_Agent.agent` (`default_agent_user`), then deploy, publish and activate:

```bash
sf project deploy start --source-dir force-app/main/default/aiAuthoringBundles --target-org my-org
sf agent publish authoring-bundle --api-name WhatsApp_Store_Agent --target-org my-org
sf agent activate --api-name WhatsApp_Store_Agent --target-org my-org

# Agent Id for the bridge (starts with 0Xx)
sf data query --target-org my-org -q "SELECT Id FROM BotDefinition WHERE DeveloperName = 'WhatsApp_Store_Agent'"
```

> On Windows PowerShell 5, don't rewrite `.agent` files with `Set-Content -Encoding utf8`: it adds a BOM and the publish fails with dozens of "Unrecognized syntax" errors.

### 3. Salesforce: External Client App for the Agent API

In `setup/external-client-app/.../WhatsApp_Bridge_oauthPlcy.ecaOauthPlcy-meta.xml`, replace `YOUR_INTEGRATION_USERNAME` with the user the client credentials flow runs as.

Then pick **one** way to get the app's credentials:

- **A. Bring your own (scriptable, no UI).** In `WhatsApp_Bridge_glbloauth.ecaGlblOauth-meta.xml`, add these two lines right above `<callbackUrl>`, with values you generate (for example `python -c "import secrets; print(secrets.token_hex(32))"`); keep them out of git:
  ```xml
  <consumerKey>YOUR_KEY</consumerKey>
  <consumerSecret>YOUR_SECRET</consumerSecret>
  ```
- **B. Let Salesforce generate them.** Deploy as is, then copy the **Consumer Key** and **Consumer Secret** from Setup → External Client App Manager → WhatsApp Bridge → Settings → OAuth Settings (Salesforce asks for a verification code sent to your email).

```bash
sf project deploy start --source-dir setup/external-client-app --target-org my-org
```

> With option A, the key and secret must be in the **first** deploy of the app. Adding a secret to an app that already exists is silently ignored and the token request fails with `invalid client credentials`.

> The run-as user's permissions are what the bridge's token can do. Use a dedicated integration user with minimal permissions outside of demo orgs.

### 4. Bridge: test with Salesforce only

```bash
cd bridge
python -m venv .venv
.venv/Scripts/activate          # Windows; use source .venv/bin/activate on macOS/Linux
pip install -r requirements.txt
cp .env.example .env            # fill in SF_INSTANCE_URL, SF_CLIENT_ID, SF_CLIENT_SECRET, SF_AGENT_ID
python chat.py 5511900000001    # chat as demo customer "Ana"
```

### 5. WhatsApp

1. In Meta for Developers, create an app with the WhatsApp use case and open **WhatsApp → API Setup**.
2. Add your phone as a test recipient, send the "hello world" template and reply to it (this opens the 24-hour conversation window).
3. Fill `WA_ACCESS_TOKEN`, `WA_PHONE_NUMBER_ID`, `WA_APP_SECRET` and a `WA_VERIFY_TOKEN` of your choice in `bridge/.env`.
4. Add yourself as a customer: set `WhatsApp_Number__c` on a Contact to your number (digits only, with country code) and give it some orders.
5. Run the bridge and a tunnel:
   ```bash
   uvicorn app:app --port 8000
   cloudflared tunnel --url http://localhost:8000
   ```
6. In **WhatsApp → Configuration**, set the callback URL to `https://<your-tunnel>/webhook`, use the same verify token, and subscribe to the `messages` field.
7. Send a WhatsApp message to the test number.

## Tests

- **Apex:** `GetCustomerOrdersTest` (5 tests, 96% coverage), including a test that a customer can't see another customer's orders.
  `sf apex run test --class-names GetCustomerOrdersTest --code-coverage --target-org my-org`
- **Bridge:** 15 pytest tests with the Agent API and Meta mocked (signature check, dedupe, session handling, expired-session retry).
  Run with `pip install -r requirements-dev.txt && pytest` inside `bridge/`; CI runs them plus `ruff` on every push.

## Native channel or bridge?

| | Native Enhanced WhatsApp channel | This bridge |
|---|---|---|
| License | Digital Engagement / Contact Center Digital add-on | None beyond Agentforce |
| Setup | Configuration only (Messaging Settings + Omni-Channel flow) | Code you host and maintain |
| Human handoff | Built in (Omni-Channel queues) | Not included yet |
| Conversation history in Salesforce | Messaging Session records | Only what the agent's actions write |
| Best for | Production | Demos, PoCs, learning, other channels |

Before using the bridge in production, plan for: Meta business verification and approved templates (messages outside the 24-hour window), Agentforce consumption costs per message, hosting with persistent session storage, LGPD/GDPR consent, and a human handoff path.

## Limitations and roadmap

- [ ] Audio messages (speech-to-text in, optional voice reply)
- [ ] Human handoff (create a Case or route to a queue)
- [ ] Persist sessions outside memory (multiple instances, restarts)
- [ ] Log conversations to Salesforce
- [ ] Deploy guide (Heroku / Cloud Run)

## License

[MIT](LICENSE)

## Author

Built by [Samuel Sales Ferreira](https://github.com/SamuelSalesFerreira), Salesforce Developer (Platform Developer I).
