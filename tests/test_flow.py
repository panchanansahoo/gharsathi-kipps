import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from backend import service as s
from backend.kipps import Kipps
from backend.main import app


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(s, "SCHEMA", "test_" + uuid.uuid4().hex)
    monkeypatch.setattr(s, "DEMO", True)
    monkeypatch.setattr(s, "now", lambda: 1800000000)
    s.init()
    yield
    with s.conn() as con:
        con.execute("drop schema " + s.SCHEMA + " cascade")


def act(actor, kind, case=None, **details):
    return s.run(actor, dict(action=kind, id=case, event=uuid.uuid4().hex, **details))


def send(user, case, txt):
    return act(user, "message", case, text=txt)


def case(i):
    return next(c for c in s.view("admin")["cases"] if c["id"] == i)


LANGS = [
    ("English", "The same problem again", "It works now", "I dispute this charge"),
    ("Bengali", "আবার একই সমস্যা হচ্ছে", "ঠিক হয়েছে", "টাকা নিয়ে আপত্তি"),
    ("Banglish", "Abar jol porchhe", "thik hoyeche", "taka niye apotti"),
    ("Hindi", "फिर वही समस्या है", "ठीक हो गया", "पैसे पर आपत्ति"),
    ("Hinglish", "phir se problem hai", "theek ho gaya", "paise ka dispute"),
]


@pytest.mark.parametrize(
    "language,issue,fixed,dispute", LANGS, ids=[x[0] for x in LANGS]
)
@pytest.mark.parametrize("plumbing", [True, False], ids=["plumbing", "electrical"])
def test_competition(db, language, issue, fixed, dispute, plumbing):
    i = "GS-1024" if plumbing else "GS-1025"
    c = case(i)
    send(c["customer"], i, issue if plumbing else dispute)
    assert case(i)["language"] == language
    if plumbing:
        assert case(i)["status"] == "Covered"
        act(c["customer"], "revisit", i, at=s.now() + 3600)
        o = case(i)["offer"]
        for action in ["accept", "start", "complete"]:
            act(c["provider"], action, i, offer=o)
        assert case(i)["used"] and case(i)["completed"] == c["completed"]
        send(c["customer"], i, fixed)
        act(c["customer"], "rate", i, rating=5)
        assert case(i)["status"] == "Resolved"
    else:
        assert case(i)["priority"] == "P2"
        send(c["customer"], i, "hello")
        assert case(i)["messages"][-1]["side"] == "customer"
        act("admin", "reply", i, text="I will review your fee.")
        assert case(i)["messages"][-1]["side"] == "operator"
        act("admin", "resolve", i, text="Fee reviewed")
        assert case(i)["status"] == "Resolved"


def new():
    return act(
        "cust1",
        "create",
        trade="Plumbing",
        pin="721636",
        at=s.now() + 7200,
        issue="Tap leaking",
        language="English",
    )["id"]


def test_booking(db, monkeypatch):
    i = new()
    act("cust1", "choose", i, provider="pro1", fee=180)
    first = case(i)["offer"]
    assert case(i)["status"] == "Pending"
    with pytest.raises(s.Rejected):
        act("pro2", "accept", i, offer=first)
    s.drain()
    assert case(i)["expires"] == s.now() + 15
    monkeypatch.setattr(s, "now", lambda: 1800000016)
    s.drain()
    assert case(i)["status"] == "Choose replacement"
    with pytest.raises(s.Rejected):
        act("pro1", "accept", i, offer=first)
    act("cust1", "choose", i, provider="pro2", fee=150)
    act("pro2", "decline", i, offer=case(i)["offer"])
    assert case(i)["status"] == "Reschedule"
    act("cust1", "reschedule", i, at=s.now() + 86400)
    assert case(i)["status"] == "Choose provider"
    act("cust1", "human", i)
    assert case(i)["priority"] == "P3"


def test_duplicate(db):
    i = new()
    act("cust1", "choose", i, provider="pro1", fee=180)
    o = case(i)["offer"]

    def accept(_):
        return act("pro1", "accept", i, offer=o)

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(accept, range(2)))
    assert case(i)["status"] == "Confirmed"
    assert (
        sum(
            j["kind"] == "confirmation" and j["case_id"] == i
            for j in s.view("admin")["jobs"]
        )
        == 1
    )
    with pytest.raises(s.Rejected):
        act("cust2", "cancel", i)
    act("cust1", "cancel", i)
    s.drain()
    assert case(i)["status"] == "Cancelled"


def test_guarantee_limits(db):
    for limit in (48, 72):
        for delta in (-1, 0, 1):
            assert s.covered(0, limit, limit * 3600 + delta, False) == (delta <= 0)
        assert not s.covered(0, limit, 2, True)
    send("cust1", "GS-1024", "sparks from the fan")
    assert case("GS-1024")["priority"] == "P0"
    assert len(s.view("pro1")["cases"]) < len(s.view("admin")["cases"])


def test_api(db):
    with TestClient(app) as client:
        assert client.get("/api/state").status_code == 200
        assert client.post("/api/kipps", json={}).status_code in (401, 403, 422, 503)
        assert (
            client.get("/api/state?actor=cust1").json()["cases"][0]["customer"]
            == "cust1"
        )
        assert client.get("/api/state?actor=unknown").status_code == 403


def test_contacts():
    import httpx

    calls = []

    def receive(req):
        calls.append(req)
        if req.method == "GET":
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "id": "abc",
                            "phone_number": "919999999999",
                            "custom_fields": {"existing": "keep"},
                        }
                    ]
                },
            )
        return httpx.Response(200, json={})

    api = Kipps("example", httpx.MockTransport(receive))
    api.save("+919999999999", {"gs_language": "Banglish"})
    assert calls[-1].method == "PATCH" and b"keep" in calls[-1].content
    assert calls[-1].headers["Authorization"] == "Api-Key example"


def test_provider_declines_via_agent(db, monkeypatch):
    i = new()
    act("cust1", "choose", i, provider="pro1", fee=180)
    o = case(i)["offer"]
    s.drain()
    monkeypatch.setattr(s, "DEMO", False)
    monkeypatch.setenv("INBOUND_SECRET", "x" * 36)
    monkeypatch.setenv("TEST_NUMBERS", "919100000001")
    with s.conn() as con:
        con.execute("update people set phone='919100000001' where id='pro1'")
    with TestClient(app) as client:
        data = {
            "action": "decline",
            "sender": "919100000001",
            "event": "d1",
            "offer": o,
            "id": i,
        }
        for _ in range(2):
            r = client.post(
                "/api/kipps", headers={"Authorization": "Bearer " + "x" * 36}, json=data
            )
            assert r.status_code == 200
            assert "options" not in r.json()
        assert case(i)["status"] == "Choose replacement"


def test_live_contact_and_send(db, monkeypatch):
    import json

    import httpx

    calls = []

    def receive(req):
        calls.append(req)
        if req.method == "GET":
            return httpx.Response(200, json={"results": []})
        return httpx.Response(200, json={"success": True})

    monkeypatch.setattr(s, "DEMO", False)
    monkeypatch.setenv(
        "KIPPS_TEMPLATES",
        json.dumps({"offer": {"name": "test_offer", "fields": ["id", "offer", "fee"]}}),
    )
    monkeypatch.setenv("KIPPS_AGENT_UUID", str(uuid.uuid4()))
    monkeypatch.setattr(
        s, "Kipps", lambda _key: Kipps("key", httpx.MockTransport(receive))
    )
    monkeypatch.setenv("TEST_NUMBERS", "919100000001,919100000002")
    with s.conn() as con:
        con.execute("update people set phone='919100000001' where id='pro1'")
        con.execute("update people set phone='919100000002' where id='cust1'")
    i = new()
    act("cust1", "choose", i, provider="pro1", fee=180)
    s.drain()
    assert case(i)["expires"] is None
    posted = [json.loads(req.content) for req in calls if req.method == "POST"]
    assert any(req.get("to") == "919100000001" for req in posted)
    assert any(req.get("custom_fields", {}).get("gs_id") == i for req in posted)
    act("pro1", "delivered", i, offer=case(i)["offer"])
    assert case(i)["expires"] == s.now() + 300


def test_revisit_failure(db):
    i = "GS-1024"
    send("cust1", i, "Same issue again")
    act("cust1", "revisit", i, at=s.now() + 3600)
    for action in ["accept", "start", "complete"]:
        act("pro1", action, i, offer=case(i)["offer"])
    send("cust1", i, "Still not fixed")
    assert case(i)["priority"] == "P1"
    with pytest.raises(s.Rejected):
        act("cust1", "revisit", i, at=s.now() + 3600)


def test_unrelated_fault(db):
    send("cust1", "GS-1024", "A different tap is leaking")
    assert case("GS-1024")["status"] != "Covered"


def test_conflict_and_stale_reminder(db, monkeypatch):
    i, j = new(), new()
    for a in [i, j]:
        act("cust1", "choose", a, provider="pro1", fee=180)
    act("pro1", "accept", i, offer=case(i)["offer"])
    with pytest.raises(s.Rejected):
        act("pro1", "accept", j, offer=case(j)["offer"])
    act("cust1", "reschedule", i, at=s.now() + 14400)
    monkeypatch.setattr(s, "now", lambda: 1800007180)
    s.drain()
    assert not any("coming up" in m["text"] for m in case(i)["messages"])


def test_priority_override_and_hold(db):
    i = new()
    act("cust1", "choose", i, provider="pro1", fee=180)
    act("pro1", "accept", i, offer=case(i)["offer"])
    act("cust1", "human", i)
    with s.conn() as con:
        assert con.execute(
            "select case_id from slots where case_id=%s", (i,)
        ).fetchone()
    act("cust1", "message", i, text="sparks and smoke", intent="fixed")
    assert case(i)["priority"] == "P0"
    act("admin", "resolve", i, text="Review complete")
    with s.conn() as con:
        assert not con.execute(
            "select case_id from slots where case_id=%s", (i,)
        ).fetchone()


def test_revisit_cannot_be_billed_after_cancel(db):
    i = "GS-1024"
    send("cust1", i, "again")
    act("cust1", "revisit", i, at=s.now() + 3600)
    act("cust1", "cancel", i)
    assert case(i)["status"] == "Covered"
    assert not case(i)["used"]


def test_expired_claim_reaches_human(db):
    i = "GS-1025"
    send("cust2", i, "fan still not working")
    assert case(i)["status"] == "Review coverage"
    send("cust2", i, "I dispute the charge")
    assert case(i)["priority"] == "P2"
    assert case(i)["reported"] is not None


def test_live_context(db, monkeypatch):
    import httpx

    monkeypatch.setattr(s, "DEMO", False)
    monkeypatch.setenv("INBOUND_SECRET", "x" * 36)
    monkeypatch.setenv("TEST_NUMBERS", "919100000001")
    from backend import main

    def handler(req):
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "phone_number": "+919100000001",
                        "custom_fields": {"gs_language": "Hindi"},
                    }
                ]
            },
        )

    monkeypatch.setattr(
        main, "Kipps", lambda _: Kipps("k", httpx.MockTransport(handler))
    )
    headers = {"Authorization": "Bearer " + "x" * 36}
    with TestClient(app) as client:
        assert client.get("/api/state?actor=admin").status_code == 401
        assert (
            client.post(
                "/api/kipps",
                headers=headers,
                json={"action": "context", "sender": "919100000002"},
            ).status_code
            == 403
        )
        msg = {"action": "context", "sender": "919100000001"}
        context = client.post("/api/kipps", headers=headers, json=msg).json()
        assert context["language"] == "Hindi" and not context["requests"]
        body = {
            **msg,
            "action": "create",
            "issue": "leak",
            "pin": "721636",
            "trade": "Plumbing",
            "at": s.now() + 5000,
            "event": "evt-1",
        }
        result = client.post("/api/kipps", headers=headers, json=body).json()
        assert result["language"] == "Hindi" and len(result["options"]) == 2
        assert (
            client.post("/api/kipps", headers=headers, json=body).json()["id"]
            == result["id"]
        )
        assert (
            len(client.post("/api/kipps", headers=headers, json=msg).json()["requests"])
            == 1
        )


def test_template_time(monkeypatch):
    import json

    import httpx

    monkeypatch.setenv(
        "KIPPS_TEMPLATES",
        json.dumps({"offer": {"name": "gs", "fields": ["visit_time"]}}),
    )
    monkeypatch.setenv("KIPPS_AGENT_UUID", str(uuid.uuid4()))

    def handler(request):
        assert json.loads(request.content)["parameters"] == [
            "01 Jan 1970, 05:30 AM IST"
        ]
        return httpx.Response(200, json={"success": True})

    api = Kipps("fake", httpx.MockTransport(handler))
    api.send("910000000001", "offer", dict(language="English", at=0))
