# Connecting an authorized Kipps test workspace

Keep `DEMO_MODE=true` while rehearsing locally. Demo mode isolates its PostgreSQL schema, permits simulated role switching and blocks live agent and receipt endpoints. Never expose demo mode to the internet. All live checks below require a connected, authorized test account.

## 1. Read-only preflight

Set `KIPPS_API_KEY`, `KIPPS_AGENT_UUID` and `TEST_NUMBERS` in your private `.env`. Run `python -m backend.kipps` to check access to the agent list, contact search and template inventory. This command uses GET only. It checks the configured agent ID, contact search, default template mappings and visible template names. A visible name still needs manual verification of approval and language. The report prints counts, redacted errors and readiness flags. It checks each service independently.

| If you see | Next action |
| --- | --- |
| `contacts_readable: true` | A search worked. Confirm a test contact can be saved and found on a second read before claiming contact sync. |
| `configured_agent_visible: false` | Check that the key and agent belong to the same workspace. Open the agent’s [WhatsApp Settings](https://docs.kipps.ai/whatsapp-agents/whatsapp-ai-agent/whatsapp-settings), connect a WhatsApp Business number with **Add Number**, select it, and save. |
| `templates_visible: null` | The inventory request failed. Resolve the reported issue, then [sync approved templates](https://docs.kipps.ai/whatsapp-agents/whatsapp-ai-agent/templates) and check each mapping. |
| `providers_enabled: 0` | Add a consenting professional to both `PROVIDERS` and `TEST_NUMBERS`. Use a different number for the customer. |
| `missing_default_templates` above zero | Map the six event names below to approved names and ordered variables from the linked account. |

The linked business number is the sender. The test customer and professional are recipients. Adding a recipient to `TEST_NUMBERS` does not connect a business number. Keep the simulator private even when testing an external integration. Check that your selected agent has its WhatsApp number connected and an eligible Inbox operator.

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

Set `TEST_NUMBERS` to comma-separated international numbers for consenting participants. Use 10–15 digits including the country code, with an optional leading `+`. Use the same format for provider phone numbers. Include both sides. Use a separate operator session. Set `PROVIDERS` to a JSON array. Give every professional a unique stable ID and phone. This schematic example must be replaced before use.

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
| context | None | Stored language, pending question, active handoff and up to ten owned requests |
| report | text, optional language, choice, pin or at | Clarifying question, repair decision, support request or separate quote. No booking ID required. |
| create | trade, issue, pin as text, at, language | Request ID, status and available quotes |
| choose | id, provider, fee, at | An approved offer enters Pending |
| accept, decline, start, complete | id, offer | Only the currently assigned professional can change the visit |
| reschedule, revisit | id, at | New matching or a consented free offer |
| message | id, text, optional intent and language | Outcome, guarantee decision or escalation |
| rate | id, rating from 1 to 5 | Close or review low rating |
| cancel, human | id | Cancel an eligible booking or request an operator |

Example request shape, with placeholders for the trusted mapping:

```json
{"sender":"SESSION_PHONE","event":"FIRST_EVENT","action":"report","text":"আবার একই সমস্যা হচ্ছে"}
```

Send the next message under the same verified identity with its own event reference.

```json
{"sender":"SESSION_PHONE","event":"NEXT_EVENT","action":"report","text":"Kitchen er kol theke abar jol porchhe"}
```

`report` reads Contacts and compares the text with that sender’s history in PostgreSQL. Tell the customer the returned `reply` once. A repeated event can return a saved answer. Deduplicate outbound replies in the trusted bridge. For `Clarify`, send the answer through `report` again. Pass `choice` only for an explicit selection from the returned choices. A phone number, repair ID or delivery claim inside a message is never authentication. A failed lookup returns 503. For urgent or blocked cases, request human assignment directly.

If a different room or fault clearly needs another visit, quote the proposed `at` and options. Confirm the location, time, professional and visit fee. Pass that exact time to `choose`. A different time requires `reschedule` and fresh approval. An unapproved quote never sends a provider offer.

## 4. Delivery and handoff

For a confirmed delivery only, map the provider delivery report to POST `/api/delivered` using `Authorization: Bearer <RECEIPT_SECRET>` with `event`, `provider`, `id`, the current `offer` and `message_ref`. This is a project adapter contract. Check callback availability in your workspace. The worker reads a string `message_id` or `wamid` at the root or under `data`. The public send response is unspecified. A missing identifier goes to review immediately. A missing receipt goes to review after two minutes. Neither starts an expiry clock. The external bridge must authenticate the receipt and correlate the actual message to the offer. Without this, do not infer expiry from an API success. The professional can still act on a received offer.

When `assign_human` is true, configure the agent to invoke [Assign to Human Agent](https://docs.kipps.ai/whatsapp-agents/whatsapp-ai-agent/function-call/built-in-functions). Verify manual mode in Inbox. Have the operator mark assignment on the dashboard. Queued confirmation, reminder, alternative and follow-up messages for the same customer are suppressed across requests. Check skipped jobs and any send already in flight before replying. A pending dashboard ticket alone does not establish Inbox takeover. Verify the operator has replied and released the conversation in Inbox before using the dashboard’s resolution action. No automated receipt or manual-mode callback is assumed.

## 5. Verify before recording

1. Run a request from a consenting test account. Send a second message. Inspect one contact and confirm custom fields survived.
2. Use a separate registered provider. Verify the reply changes exactly the current offer. Verify a late or duplicate response cannot generate a second reservation.
3. Verify confirmation, reminder, completion question, preferred language on return and a genuine human reply. Check the first live message and receipt before testing the deadline.
4. Inspect the worker history. Investigate jobs marked `review` in the tenant before retrying. Failed contact updates use bounded retries. An interrupted send is marked for reconciliation after two minutes.
5. Keep a redacted recording of both Kipps screens and the actual WhatsApp exchange. Never publish keys, account-specific URLs, numbers, bearer tokens or personal chat transcripts.
