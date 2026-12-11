# Agentforce WhatsApp Bridge

[![Bridge CI](https://github.com/SamuelSalesFerreira/agentforce-whatsapp-bridge/actions/workflows/bridge-ci.yml/badge.svg)](https://github.com/SamuelSalesFerreira/agentforce-whatsapp-bridge/actions/workflows/bridge-ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
![Agentforce](https://img.shields.io/badge/Agentforce-Agent%20Script-00A1E0?logo=salesforce&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)

Demo an **Agentforce** agent on **WhatsApp** in minutes, with your own phone and no channel setup.

> **For demos and proofs of concept.** In production, use Salesforce's native WhatsApp channel (see [Demo bridge or native channel?](#demo-bridge-or-native-channel)).

A small, open-source bridge between WhatsApp (self-hosted **WAHA** with your own number, or a **Meta Cloud API** test number) and the **Agentforce Agent API**, plus a complete demo: a store agent that answers customers about *their own* orders, in Portuguese.

---

## Why

Showing a customer an Agentforce agent on WhatsApp usually means setting up the messaging channel, a WhatsApp Business number and Meta business verification, which takes days and has a cost before the customer has even seen the idea.

This bridge skips that for the demo:

- runs on a free **Developer Edition** org and **your own WhatsApp** (no business number);
- has a **mock mode**, so you can rehearse the demo without calling the agent;
- keeps the **security of a real conversation**: customers only see their own orders, and the agent refuses manipulation attempts;
- doubles as a working, end-to-end **example of the Agent API**, instead of `curl` snippets.

Once the customer says yes, the implementation goes through the standard path: Salesforce's native WhatsApp channel.

## How it works

```mermaid
sequenceDiagram
    participant C as Customer (WhatsApp)
    participant M as Meta Cloud API or WAHA
    participant B as Bridge (FastAPI)
    participant A as Agentforce Agent API
    participant S as Salesforce (Apex + data)

    C->>M: "Cadê meu pedido?"
    M->>B: Signed webhook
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
| `bridge/` | Python bridge: `app.py` (webhook server), `agentforce.py` (Agent API client), `whatsapp.py` (Meta), `waha_whatsapp.py` (WAHA), `mock_agent.py` (offline agent), `chat.py` (terminal tester) |

## Security model

A customer must only ever see their own orders, so identity never comes from what they type:

1. **Identity comes from WhatsApp.** The bridge takes the sender's `wa_id` from the signed webhook and sends it to the agent as a session variable.
2. **The model can't change it.** The action input is bound to that variable (`with customerPhone = @variables.customer_phone`), not slot-filled by the LLM. Asking "show me the orders of number X" doesn't work. That's tested in the demo.
3. **Apex respects permissions.** Queries run `WITH USER_MODE` as the Einstein Agent User, which only has the `WhatsApp_Store_Access` permission set.
4. **Webhooks are verified.** Every POST is checked against `X-Hub-Signature-256` (Meta App Secret) or `X-Webhook-Hmac` (WAHA HMAC key); duplicates are dropped.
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
- For the WhatsApp part, one of: [Docker](https://www.docker.com/) and any WhatsApp account (WAHA), or a [Meta for Developers](https://developers.facebook.com/) app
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

Pick one provider and set `WA_PROVIDER` in `bridge/.env`. Want to try the WhatsApp side before connecting Salesforce? Set `AGENT_PROVIDER=mock` and the bridge answers with canned replies, without calling the Agent API.

All options share these steps:

- Add yourself as a customer: set `WhatsApp_Number__c` on a Contact to your number (digits only, with country code) and give it some orders.
- Run the bridge (and, for Meta, a tunnel):
  ```bash
  uvicorn app:app --port 8000
  cloudflared tunnel --url http://localhost:8000
  ```

#### Option A: WAHA with your own phone (recommended for demos)

[WAHA](https://waha.devlike.pro/) is a self-hosted WhatsApp HTTP API that links a regular WhatsApp account through a QR code, like WhatsApp Web. With `WAHA_SELF_CHAT=true` you only need **one phone**: you talk to the agent in WhatsApp's *Message yourself* chat, and the bot never answers your other conversations.

1. In `bridge/.env`, set `WA_PROVIDER=waha`, `WAHA_SELF_CHAT=true` and two random strings in `WAHA_API_KEY` and `WAHA_HMAC_KEY`.
2. Start WAHA (it calls the bridge at `host.docker.internal:8000`, so no tunnel is needed):
   ```bash
   docker compose --env-file .env -f docker-compose.waha.yml up -d
   ```
3. Open http://localhost:3000/dashboard (user `admin`, password = your `WAHA_API_KEY`), and scan the QR code of the `default` session with WhatsApp → **Linked devices**.
4. Run the bridge (`uvicorn app:app --port 8000`) and send a message in your *Message yourself* chat. Replies start with 🤖.

> WAHA is not an official WhatsApp API and links your personal account. Use it only for demos, never with real customers.

#### Option B: Meta WhatsApp Cloud API test number

1. In Meta for Developers, create an app with the WhatsApp use case and open **WhatsApp → API Setup**.
2. Add your phone as a test recipient, send the "hello world" template and reply to it (this opens the 24-hour conversation window).
3. In `bridge/.env`, set `WA_PROVIDER=meta`, `WA_ACCESS_TOKEN`, `WA_PHONE_NUMBER_ID`, `WA_APP_SECRET` and a `WA_VERIFY_TOKEN` of your choice.
4. In **WhatsApp → Configuration**, set the callback URL to `https://<your-tunnel>/webhook`, use the same verify token, and subscribe to the `messages` field.
5. Send a WhatsApp message to the test number.

## Tests

- **Apex:** `GetCustomerOrdersTest` (5 tests, 96% coverage), including a test that a customer can't see another customer's orders.
  `sf apex run test --class-names GetCustomerOrdersTest --code-coverage --target-org my-org`
- **Bridge:** 24 pytest tests with the Agent API, Meta and WAHA mocked (signature checks, dedupe, self-chat loop protection, session handling, expired-session retry).
  Run with `pip install -r requirements-dev.txt && pytest` inside `bridge/`; CI runs them plus `ruff` on every push.

## Demo bridge or native channel?

| | Native Enhanced WhatsApp channel | This bridge |
|---|---|---|
| License | Digital Engagement / Contact Center Digital add-on | None beyond Agentforce |
| Setup | Configuration only (Messaging Settings + Omni-Channel flow) | Code you host and maintain |
| Human handoff | Built in (Omni-Channel queues) | Not included yet |
| Conversation history in Salesforce | Messaging Session records | Only what the agent's actions write |
| Best for | **Production** | Demos, PoCs and learning |

The bridge is not meant for production. Real customer conversations need what the native channel already gives you: a verified WhatsApp sender, approved templates, human handoff, conversation history in Salesforce, and support. Agentforce consumption costs per message apply either way.

## Limitations and roadmap

- [ ] Audio messages (speech-to-text in, optional voice reply)
- [ ] Human handoff (create a Case or route to a queue)
- [ ] Step-by-step demo script for pre-sales

## License

[MIT](LICENSE)

## Author

Built by [Samuel Sales Ferreira](https://github.com/SamuelSalesFerreira)
