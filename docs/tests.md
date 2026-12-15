# Verification report

**15 December 2026 · Local PostgreSQL and simulated message transport.** These are scripted test results. They measure software behavior on fixed inputs and do not measure customer satisfaction, recognition accuracy on unseen language or live delivery.

| Input style | Tap fault at 60 hours | Electrical charge dispute at 60 hours |
| --- | --- | --- |
| English | P01 · Pass | E01 · Pass |
| Hindi | P02 · Pass | E02 · Pass |
| Bengali | P03 · Pass | E03 · Pass |
| Hinglish | P04 · Pass | E04 · Pass |
| Banglish | P05 · Pass | E05 · Pass |

The plumbing runs assert that coverage is offered, consent leads to a return visit, completion preserves the first guarantee clock, user confirmation is collected and the rated case closes. The electrical runs assert a P2 ticket, paused replies, a simulated operator response and an explicit resolution. A separate test checks the expired-coverage explanation before a dispute.

**Measured locally** — 10/10 scenario assertions passed, including 5/5 plumbing confirmations and 5/5 simulated handoffs. The full Python suite passed 25/25. Additional tests exercise conflicting offers, authorization, pending delivery, stale reminders, repeat visits, unexpected text, P0 and P1 escalation, and mock HTTP requests for contact lookup and template sends. The FastAPI test client emitted a deprecation warning about its HTTP transport.

**Browser checks** — Chrome at 1440 × 900 and 390 × 844 exercised the two demo outcomes and checked horizontal overflow and browser errors. The 2 minute 12 second silent captioned walkthrough uses captured application states with edited timing. It is reproducible with `node walkthrough.mjs` inside `web`, Chrome, FFmpeg and a local demo. Recording resets the demo database and replaces the local MP4.

**Pending** — Check the live account’s agent identity, custom fields, approved template mapping, phone delivery receipts and actual Inbox takeover. Verify the Compose build on a running Docker daemon. The Compose configuration was parsed locally. The native Windows application was tested against local PostgreSQL. No real WhatsApp conversations were used to derive these counts.

## Reproduce

With the development environment running and the virtual environment activated:

```sh
python -m pytest -q
npm run build --prefix web
npm run smoke --prefix web
```

The smoke script defaults to `http://127.0.0.1:8791`. Override `DEMO_URL` for a different local port. It checks demo mode before resetting sample requests. Tests create temporary database schemas using names starting with `test_`. Use a dedicated test database with permission to create and drop those schemas.
