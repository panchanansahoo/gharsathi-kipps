# GharSathi

**The technician marked the repair complete. The customer says the tap still leaks. Who fixes it, and who pays for the second visit?**

A returning customer has two repairs, both completed 60 hours ago. GharSathi asks which repair failed only when the message is ambiguous. A kitchen tap leak can qualify for a ₹0 return, an expired fan repair can go to an operator, and a new bathroom leak gets a separate quote. The customer can switch from Bengali to Banglish without repeating a PIN or booking number.

**Customer Support** is the primary track. Sales enters only when new work is needed and the customer approves it.

[Watch the 3 min 18 s captioned local demo](./GharSathi-walkthrough.mp4) · [Run locally](#run-locally) · [Kipps setup](./kipps/SETUP.md) · [Test evidence](./docs/tests.md)

![GharSathi asking which repair failed in Bengali while keeping both original repairs intact](docs/returning-customer.png)

**Measured on sample data** — 56/56 Python tests passed, including 15/15 returning-customer scenarios across five language styles. Chrome replayed all 15 scenarios. Live Kipps verification remains open. These results describe scripted inputs.

## What you can run

The local demo uses FastAPI, a real PostgreSQL database, a Python job worker and a responsive React dashboard. Contacts, WhatsApp messages and operator replies are simulated in demo mode. All sample identities, jobs, visit fees and guarantee periods are fictional.

The repository includes a live Kipps API adapter, an authenticated agent endpoint, a receipt adapter and [agent instructions](./kipps/agent.md). Connecting them requires an authorized account, sender metadata, approved templates and a reachable HTTPS endpoint. The recorded walkthrough demonstrates the local application. It does not certify a live WhatsApp delivery or Inbox transfer.

## Try three outcomes for one customer

Choose **Report a problem**. Leave Ananya Sen selected. Start with a message and let the app identify the repair. Use **Reset demo** between independent scenarios. It restores nine requests for eight fictional customers and clears the shared demo queue.

| Customer message | Expected decision | What to verify |
| --- | --- | --- |
| **আবার একই সমস্যা হচ্ছে** (“It’s happening again”). Then type **Kitchen er kol theke abar jol porchhe**. | One clarification, then GS-1024. The original 72-hour guarantee covers the same leak. | Approve the ₹0 revisit. In **Provider jobs**, accept, start and complete. In **Customer chat**, choose **Thik hoyeche** and a rating. A completed revisit uses the one return allowance. |
| **Fan ta abar cholchhe na** (“The fan stopped again”). | GS-1032. The 48-hour guarantee expired. The explanation comes before any dispute. | Choose **I dispute this charge**, then send another message. The bot stays quiet. Open the P2 support ticket, send a demo reply and review it in chat. |
| **Kitchen tap is fine, bathroom tap leaking** | A separate quote with a proposed time, professional and fee. | Choose **Decline quote**. No offer goes out. Report the kitchen leak again. The older kitchen job and its unused guarantee remain available. |

On an accepted new quote, **Provider jobs** lets the professional decline. The customer must approve any replacement. After two unsuccessful offers in a slot, choose another time or a human. **Event history** distinguishes simulated sends, accepted API submissions, verified receipts and cases needing review.

![Support desk with the original plumbing guarantee](docs/service-desk.png)

## Run locally

Use a recent Docker Compose with optional env-file support or use the native setup. Keep demo mode on loopback because it intentionally lets a single evaluator play all roles.

### Docker Compose

```sh
docker compose up --build
```

Open [the service desk](http://127.0.0.1:8791). The default Compose profile uses a private database network and a demo-only password. Change it before running with real data. The database persists between restarts. Stop with `docker compose down`.

### Windows x64 with Python 3.12, Node 24 and npm

From the repository root in PowerShell, run the following on a fresh checkout without a pre-existing `.env`.

```powershell
.\scripts\start.ps1
```

This installs dependencies, starts the optional Windows PostgreSQL binary on 127.0.0.1 port 55439, writes its generated local password into ignored files, builds the UI and runs the worker and API. Open [the service desk](http://127.0.0.1:8791). Stop the API and worker with Ctrl+C. To stop the private database, run `.\web\node_modules\@embedded-postgres\windows-x64\native\bin\pg_ctl.exe -D .cache\pg stop`.

### Existing PostgreSQL server

Use a dedicated empty database whose account can create schemas. Copy `.env.example` to `.env`, set `DATABASE_URL` and keep `DEMO_MODE=true`. In a Python 3.12 virtual environment run the following from the root.

```sh
python -m pip install -r requirements.txt
npm ci --prefix web
npm run build --prefix web
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8791
```

In a second terminal with the same virtual environment run `python -m backend.worker`. The API and worker initialize the schema on startup. Use one worker for this pilot. A running worker is needed for scheduled timeouts and reminders when no one is interacting with the app.

## How Kipps powers the workflow

1. **Save.** The [Kipps WhatsApp Agent](https://docs.kipps.ai/whatsapp-agents/whatsapp-ai-agent/function-call/api-function) asks for missing details and calls the authenticated backend. A sync job looks up the verified phone in Contacts and creates or updates the profile. A returning session reads Contacts again. A more recent local language choice takes priority over a delayed sync. Detailed history stays in PostgreSQL.
2. **Act.** The service filters providers by trade, verification, PIN, availability and existing one-hour reservations. It sorts by rating, fee and ID. The customer approves a named quote. A professional can respond through the agent or dashboard. Only the current provider can confirm an open offer. Both paths use the same transaction.
3. **Follow up.** The worker schedules confirmations, reminders and post-visit checks using Kipps template sends in live mode. It checks the current offer and handoff state again before delivery. An API submission alone never starts the response clock.
4. **Resolve or hand off.** The agent submits the original complaint through `report`. [Customer intake](backend/intake.py) compares the room, fixture and fault against repairs owned by the verified sender. It holds the first report time and possible matches while clarifying. It offers one qualifying revisit after consent or requests [Kipps human assignment](https://docs.kipps.ai/whatsapp-agents/whatsapp-ai-agent/function-call/built-in-functions). The operator replies in Inbox and tracks the outcome on the admin dashboard.

![Architecture of the provider dashboard, agent, worker, Contacts and Inbox](docs/architecture.svg)

```mermaid
flowchart TD
  A[WhatsApp request] --> B[Save contact and request]
  B --> C[Customer approves quote]
  C --> D{Provider accepts?}
  D -->|No, first offer| C
  D -->|Two failures| E[Reschedule or ask for a person]
  D -->|Yes| F[Confirm and remind]
  F --> G[Provider completes visit]
  G --> H{Customer confirms repair?}
  H -->|Yes| I[Collect feedback and close]
  H -->|Silence| J[Keep awaiting confirmation]
  H -->|No| O{Which repair failed?}
  O -->|Ambiguous| P[Save first report time and clarify]
  P --> O
  O -->|Different job| Q[Quote separately]
  Q -->|Approved| C
  Q -->|Declined or ignored| R[No offer]
  O -->|Same repair| K{Free revisit available?}
  K -->|Yes| L[Ask for consent and book return]
  L --> D
  K -->|Expired| M[Explain terms and offer support]
  K -->|Unclear or repeated failure| N[Human support]
  M -->|Dispute| N
  E -->|Help| N
  E -->|New time| C
```

## Design boundaries

- The provider has five minutes after verified delivery, or 15 seconds in demo mode. Reminders run 30 minutes before a visit, or 30 seconds in demo mode. A stale action cannot replace an accepted booking. A missing message reference or unverified delivery is flagged for review.
- The policy uses the report time and includes the expiry instant. A completed return visit consumes the entitlement. A cancellation does not. These are fictional project rules, defined in `backend/service.py` for this pilot.
- A P0 safety concern requests urgent human help. P1 covers a failed revisit. P2 covers billing disputes and unclear coverage. P3 covers routine human assistance. The app does not dispatch emergency services.
- The contact model, booking aggregate, slot reservations, action receipts, timeline and job queue are defined in [schema.sql](backend/schema.sql). A transaction-level advisory lock serializes state changes for a small pilot. Use migrations and finer-grained locking before scaling.
- A bounded multilingual vocabulary and structured choices support the demo. Ambiguous cases may need an operator. The live agent supplies original text and can signal safety concerns. This pilot does not claim general language understanding. The template payload mapping must be validated for the organization. A worker marks uncertain sends for review rather than repeating them blindly.
- No card payments, live GPS or voice integration are required. No sensitive data or real identifiers belong in demo screenshots, recordings or test fixtures.

## Verification and source

Run `python -m pytest -q` from the root. Tests create and remove uniquely named PostgreSQL schemas. Run `npm --prefix web run smoke` against a **disposable demo** with Chrome installed. It resets demo data. The [verification report](docs/tests.md) distinguishes automated checks from outstanding live tests.

The service rules, dashboards, fixtures and test scripts were written for this workflow. The project uses FastAPI, Psycopg, PostgreSQL, HTTPX, React, Vite, Tailwind CSS, Lucide, Fontsource, Pytest and Playwright. The optional native Windows runtime uses embedded-postgres. The recording uses FFmpeg. Dependency versions are in `requirements.txt` and `web/package-lock.json`.
