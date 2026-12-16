# Verification report

**16 December 2026 · Local PostgreSQL and simulated message transport.** These are scripted test results. They measure software behavior on fixed inputs and do not measure customer satisfaction, recognition accuracy on unseen language or live delivery.

## One customer, two repairs, three outcomes

| Input style | Kitchen leak after one clarification | Fan expired, then disputed | Separate bathroom quote declined |
| --- | --- | --- | --- |
| English | GS-1024 · covered | GS-1032 · P2 | New ID · cancelled |
| Hindi | GS-1024 · covered | GS-1032 · P2 | New ID · cancelled |
| Bengali | GS-1024 · covered | GS-1032 · P2 | New ID · cancelled |
| Hinglish | GS-1024 · covered | GS-1032 · P2 | New ID · cancelled |
| Banglish | GS-1024 · covered | GS-1032 · P2 | New ID · cancelled |

**15 passed, 0 failed, 0 skipped** in the new decision matrix. Each test starts with isolated sample history. The assertions compare the selected repair and the untouched alternative, language, price or expiry and absence of offers before approval. All five ambiguous reports needed one clarification. No test supplied a booking ID or repeated the PIN for the returning customer. All five eligible cases generated one offer after consent. All five disputed cases received a simulated operator reply. No declined quote dispatched a professional. See [exact messages and assertions](../tests/test_flow.py) and the [sanitized run log](local-results.json).

**56/56 Python tests passed** in the full suite, including the 15 above. Earlier checks cover five plumbing closures and five billing handoffs. The new integration checks cover phone numbers with an optional leading plus, an agent without a connected number, and redaction of unexpected API errors. Other checks include the following.

- A Bengali complaint at 71 hours 59 minutes followed by a Banglish clarification at 72 hours 2 minutes preserves eligibility. Both guarantee boundaries include the final second.
- A newer bathroom quote cannot hide the kitchen repair. Retrying a quote approval creates one offer. A second customer cannot select another customer’s repair.
- Two acceptances yield one confirmation. A submitted template without delivery proof cannot trigger provider expiry. Wrong, late and duplicate delivery reports cannot extend the window.
- A human takeover suppresses scheduled messages on a second booking. A mock HTTP outage during contact lookup blocks complaint processing. An out-of-date time cannot authorize an offer.

The FastAPI test client emitted one Starlette deprecation warning about its HTTP transport. HTTP checks use local mock responses.

**Chrome passed 15/15 browser replays** in addition to the original visit and escalation checks. The English replays ran at 390 × 844. Four other language styles ran at 1440 × 900. The smoke script checks overflow in captured states, page errors and offer side effects. These browser replays exercise the same scenarios as the backend matrix. They are counted separately.

**Video** — The 3 minute 18 second silent walkthrough uses real simulator screens with captions and edited timing. Reproduce it with `node walkthrough.mjs` inside `web`, Chrome, FFmpeg and a loopback demo. Recording resets demo data and replaces the local MP4.

**Live evidence** — 0 end-to-end live scenarios run. A separate read-only check reached Kipps Contacts. An unlinked WhatsApp number blocked template discovery. No customer messages were sent during that check. Confirm sender identity, exact Contacts field readback, template approval and phone delivery, professional WhatsApp acceptance and operator takeover in the same Inbox conversation. The Windows native build was tested. Docker Compose still needs a running daemon for a full check.

## Reproduce

With the development environment running and the virtual environment activated:

```sh
python -m pytest -q --junitxml=.cache/results.xml
python scripts/test_summary.py
npm run build --prefix web
npm run smoke --prefix web
```

The smoke script defaults to `http://127.0.0.1:8791`. Override `DEMO_URL` for a different local port. It checks demo mode before resetting sample requests. Tests create temporary database schemas using names starting with `test_`. Use a dedicated test database with permission to create and drop those schemas.
