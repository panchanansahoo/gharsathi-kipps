# Connecting an authorized Kipps test workspace

Keep `DEMO_MODE=true` while rehearsing locally. Demo mode isolates its PostgreSQL schema, permits simulated role switching and blocks live agent and receipt endpoints. Never expose demo mode to the internet. All live checks below require a connected, authorized test account.

## 1. Read-only preflight

Set `KIPPS_API_KEY` and `KIPPS_AGENT_UUID` in your private `.env`. Run `python -m backend.kipps` to check access to the agent list, contact search and template inventory. This command does not send messages or write contacts. Check that your selected agent has its WhatsApp number connected and an eligible Inbox operator.

The integration uses the [Kipps Swagger reference](https://backend.kipps.ai/api/docs/) and [public OpenAPI schema](https://backend.kipps.ai/api/schema/). The base URL is `https://backend.kipps.ai`. Use `Authorization: Api-Key <key>` only in server-side requests to Kipps.

| Kipps endpoint | Use |
| --- | --- |
| GET /integrations/external/whatsapp/agents/ | Check authorized agents |
| GET /integrations/external/whatsapp/templates/ | Check approved template inventory and language |
| GET /integrations/external/whatsapp/template-fields/ | Inspect parameters using template_id and optional agent_uuid |
| GET /api/v1/contacts/contacts/?search=… | Match the exact normalized phone in the returned results |
| POST /api/v1/contacts/contacts/ | Create a missing contact with WhatsApp source |
| PATCH /api/v1/contacts/contacts/{id}/ | Merge GharSathi fields with existing custom fields |
| POST /integrations/external/whatsapp/send-template/ | Send to an allowlisted recipient using agent_uuid, to, template_name and parameters |

## 2. Map contacts and templates

Create or map text fields `gs_id`, `gs_language`, `gs_trade`, `gs_pin`, `gs_provider`, `gs_status`, `gs_hours`, `gs_completed`, `gs_rating` and `gs_paused`. Check the exact custom-field keys and readback format on a synthetic contact. If the tenant requires field IDs, adjust `backend/kipps.py` before sending. The backend uses an exact digit match and stores the language preference in the contact. Bookings and their original terms remain in PostgreSQL.

Set `TEST_NUMBERS` to comma-separated international digits without plus signs or spaces for consenting test numbers. Include both sides. Use a separate operator session. Set `PROVIDERS` to a JSON array. Give every professional a unique stable ID and phone. This schematic example must be replaced before use.

```json
[{"id":"pro1","role":"provider","name":"Demo plumber","phone":"REPLACE_WITH_DIGITS","profile":{"trade":"Plumbing","fee":180,"rating":4.9,"verified":true,"available":true,"pins":["721636"]}}]
```

Use `Electrical` for electricians. Fees are integer rupees. Add two professionals per trade to test reassignment. The demo models one-hour visits. The matching rules check availability through the provider’s configured available flag and booked slots. Do not promise availability until a provider accepts.

Set `KIPPS_TEMPLATES` to a single-line JSON object. Match these illustrative names and field order to the actual approved templates in your account. A key such as `followup.Bengali` overrides the corresponding generic entry. Confirm the accepted parameter format for each template. The public schema leaves the parameters field unconstrained.

```json
{
  "offer":{"name":"gs_offer","fields":["id","offer","trade","pin","visit_time","fee"]},
  "confirmation":{"name":"gs_confirm","fields":["id","visit_time","fee"]},
  "reminder":{"name":"gs_remind","fields":["id","visit_time"]},
  "followup":{"name":"gs_outcome","fields":["id"]},
  "alternatives":{"name":"gs_options","fields":["id"]},
  "cancellation":{"name":"gs_cancel","fields":["id","offer"]}
}
```

The `at` field is Unix seconds. Use `visit_time` for a human-readable IST date in a template. Confirm that all variables appear correctly on the recipient’s phone. The app uses the direct template API. If using campaigns instead, check [campaign sending hours](https://docs.kipps.ai/workflow-campaign/setup). Never represent a submitted template as a delivered message.

## 3. Connect the agent

Generate unrelated random secrets of at least 32 characters for `INBOUND_SECRET` and `RECEIPT_SECRET`. Use `DASHBOARD_TOKENS` as a JSON object mapping `admin` and each provider ID to unique random tokens of at least 32 characters. Keep these in the private environment. Live dashboard tokens are entered on the sign-in screen and kept in memory.

Set `DEMO_MODE=false` for both API and worker, restart them and use a TLS reverse proxy with request limits. Expose only the integration routes required by Kipps. Keep the administrative interface private. In the [WhatsApp API Function](https://docs.kipps.ai/whatsapp-agents/whatsapp-ai-agent/function-call/api-function) configure POST `/api/kipps` with JSON and `Authorization: Bearer <INBOUND_SECRET>`. This is a GharSathi endpoint and uses a different credential from the Kipps key.

**Identity is required.** Bind `sender` to trusted session metadata and `event` to a unique, stable platform event reference. The same action retry must reuse its reference. Do not let a language model or end user provide these values. If the account cannot bind them, use a verified server-side integration between the two systems. Leave mutations disabled until this mapping is proven.

Every request has `sender` and `action`. Every mutation also needs `event`. Times use Unix seconds. Match the following tools to the [agent instructions](agent.md).

| Action | Additional fields | Expected result |
| --- | --- | --- |
| context | None | Stored language and up to ten owned requests. Ask the customer to disambiguate. |
| create | trade, issue, pin as text, at, language | Request ID, status and available quotes |
| choose | id, provider, fee | An approved offer enters Pending |
| accept, decline, start, complete | id, offer | Only the currently assigned professional can change the visit |
| reschedule, revisit | id, at | New matching or a consented free offer |
| message | id, text, optional intent and language | Outcome, guarantee decision or escalation |
| rate | id, rating from 1 to 5 | Close or review low rating |
| cancel, human | id | Cancel an eligible booking or request an operator |

Example request shape, with placeholders for the trusted mapping:

```json
{"sender":"SESSION_PHONE","event":"EVENT_ID","action":"message","id":"GS-EXAMPLE","text":"Abar jol porchhe","language":"Banglish","intent":"again"}
```

## 4. Delivery and handoff

For a confirmed delivery only, map the provider delivery report to POST `/api/delivered` using `Authorization: Bearer <RECEIPT_SECRET>` with `event`, `provider`, `id` and the current `offer`. This is an adapter contract, not an assertion that the account exposes that callback. The external bridge must authenticate the receipt and correlate the actual message to the offer. Without this, do not infer expiry from an API success. The professional can still act on a received offer.

When `assign_human` is true, configure the agent to invoke [Assign to Human Agent](https://docs.kipps.ai/whatsapp-agents/whatsapp-ai-agent/function-call/built-in-functions). Verify manual mode in Inbox. Have the operator mark assignment on the dashboard. Routine queued messages are suppressed for the case. Verify the operator has replied and released the conversation in Inbox before using the dashboard’s resolution action. No automated receipt or manual-mode callback is assumed.

## 5. Verify before recording

1. Run a request from a consenting test account. Send a second message. Inspect one contact and confirm custom fields survived.
2. Use a separate registered provider. Verify the reply changes exactly the current offer. Verify a late or duplicate response cannot generate a second reservation.
3. Verify confirmation, reminder, completion question, preferred language on return and a genuine human reply. Check the first live message and receipt before testing the deadline.
4. Inspect the worker history. Investigate jobs marked `review` in the tenant before retrying. Failed contact updates use bounded retries. An interrupted send is marked for reconciliation after two minutes.
5. Keep a redacted recording of both Kipps screens and the actual WhatsApp exchange. Never publish keys, account-specific URLs, numbers, bearer tokens or personal chat transcripts.
