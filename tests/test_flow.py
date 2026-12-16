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
    assert offers()[0]["state"] == "review"
    with pytest.raises(s.Rejected):
        act("pro1", "delivered", i, offer=case(i)["offer"])
    assert case(i)["expires"] is None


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


TAP, FAN = "GS-1024", "GS-1032"
TRIALS = [
    (
        "English",
        "It's happening again",
        "Kitchen tap leaking again",
        "Fan stopped again",
        "Kitchen tap is fine, bathroom tap leaking",
        "I dispute this charge",
    ),
    (
        "Hindi",
        "फिर वही समस्या है",
        "रसोई का नल फिर टपक रहा है",
        "पंखा फिर नहीं चल रहा",
        "रसोई का नल ठीक है, बाथरूम का नल टपक रहा है",
        "शुल्क पर आपत्ति है",
    ),
    (
        "Bengali",
        "আবার একই সমস্যা হচ্ছে",
        "রান্নাঘরের কল থেকে আবার জল পড়ছে",
        "পাখা আবার চলছে না",
        "রান্নাঘরের কল ঠিক আছে, বাথরুমের কল থেকে জল পড়ছে",
        "টাকা নিয়ে আপত্তি",
    ),
    (
        "Hinglish",
        "Phir wahi problem hai",
        "Kitchen ka nal phir leak ho raha hai",
        "Fan phir nahi chal raha",
        "Kitchen theek hai, bathroom ka nal leak ho raha hai",
        "Paise ka dispute",
    ),
    (
        "Banglish",
        "Abar eki samasya",
        "Kitchen er kol theke abar jol porchhe",
        "Fan ta abar cholchhe na",
        "Kitchen thik ache, bathroom er kol theke jol porchhe",
        "Taka niye apotti",
    ),
]


def report(text, user="cust1", **extra):
    from backend.intake import report as process

    return process(user, {"text": text, "event": uuid.uuid4().hex, **extra})


def offers():
    return [j for j in s.view("admin")["jobs"] if j["kind"] == "offer"]


@pytest.mark.parametrize(
    "lang,vague,tap,fan,bath,dispute", TRIALS, ids=[row[0] for row in TRIALS]
)
@pytest.mark.parametrize("branch", ["covered", "expired", "new"])
def test_returning(db, lang, vague, tap, fan, bath, dispute, branch):
    original, other = case(TAP), case(FAN)
    if branch == "covered":
        q = report(vague)
        assert q["language"] == lang and {x["id"] for x in q["choices"]} == {TAP, FAN}
        assert case(TAP) == original and case(FAN) == other and not offers()
        r = report(tap)
        assert r["id"] == TAP and r["status"] == "Covered" and "₹0" in r["reply"]
        assert case(FAN) == other and not offers()
        act("cust1", "revisit", TAP, at=s.now() + 3600)
        assert len(offers()) == 1 and case(TAP)["fee"] == 0
    elif branch == "expired":
        r = report(fan)
        assert (
            r["id"] == FAN and r["status"] == "Review coverage" and "48" in r["reply"]
        )
        assert report(dispute)["priority"] == "P2"
        assert case(TAP) == original and not offers()
        assert not report("hello")["reply"]
        act("admin", "reply", FAN, text="I'll review this charge.")
        assert case(FAN)["messages"][-1]["side"] == "operator"
    else:
        r = report(bath)
        assert r["id"] not in {TAP, FAN} and r["status"] == "Choose provider"
        assert r["options"][0]["fee"] == 180 and r["at"] > s.now()
        s.drain()
        assert not offers()
        act("cust1", "cancel", r["id"])
        assert not offers() and case(TAP) == original and case(FAN) == other
    assert r["language"] == lang and r["reply"] and not r.get("choices")


def test_near_expiry_and_identity(db, monkeypatch):
    start = case(TAP)["completed"] + 72 * 3600 - 60
    monkeypatch.setattr(s, "now", lambda: start)
    q = report("আবার একই সমস্যা হচ্ছে", event="start")
    with pytest.raises(s.Rejected):
        report("tap", choice="GS-1025")
    with pytest.raises(s.Rejected):
        report("tap", user="cust2", choice=TAP)
    monkeypatch.setattr(s, "now", lambda: start + 180)
    r = report("Kol theke jol porchhe", event="end")
    assert (
        r["status"] == "Covered"
        and r["language"] == "Banglish"
        and case(TAP)["reported"] == start
    )
    assert report("other", event="start") == q and report("other", event="end") == r


def test_new_quote_replay_and_preference(db):
    q = report("Bathroom tap is leaking")
    confirm = dict(
        action="choose", id=q["id"], provider="pro1", fee=180, event="approval"
    )
    s.run("cust1", confirm)
    s.run("cust1", confirm)
    assert len(offers()) == 1
    assert report("রান্নাঘরের কল থেকে আবার জল পড়ছে")["id"] == TAP
    act("pro1", "accept", q["id"], offer=case(q["id"])["offer"])
    s.drain()
    with s.conn() as con:
        assert s.people(con)["cust1"]["language"] == "Bengali"
    assert case(TAP)["status"] == "Covered" and not case(TAP)["used"]


@pytest.mark.parametrize(
    "message,priority", [("Sparks from the fan", "P0"), ("I need a human", "P3")]
)
def test_bypass(db, message, priority):
    a, b = case(TAP), case(FAN)
    report("Same problem again")
    r = report(message)
    assert r["priority"] == priority and r["assign_human"]
    assert case(TAP) == a and case(FAN) == b and not offers()
    assert report("the tap")["reply"] == ""
    with pytest.raises(s.Rejected):
        act("cust1", "revisit", "GS-1026", at=s.now() + 7000)


def test_authorized_receipt(db, monkeypatch):
    import httpx

    def fake(req):
        if req.method == "GET":
            return httpx.Response(200, json={"results": []})
        return httpx.Response(
            200, json={"success": True, "data": {"message_id": "msg-123"}}
        )

    monkeypatch.setenv("RECEIPT_SECRET", "r" * 40)
    monkeypatch.setenv("TEST_NUMBERS", "919100000001")
    monkeypatch.setenv("KIPPS_AGENT_UUID", "fake-agent")
    monkeypatch.setenv(
        "KIPPS_TEMPLATES", '{"offer":{"name":"fixture","fields":["offer"]}}'
    )
    monkeypatch.setattr(
        s, "Kipps", lambda key: Kipps("test", httpx.MockTransport(fake))
    )
    with s.conn() as con:
        con.execute("update people set phone='919100000001' where id='pro1'")
        con.execute("update people set phone='919100000002' where id='cust1'")
    monkeypatch.setattr(s, "DEMO", False)
    i = new()
    x = act("cust1", "choose", i, provider="pro1", fee=180)
    s.drain()
    assert offers()[0]["message_ref"] == "msg-123"
    monkeypatch.setattr(s, "now", lambda: 1800000200)
    s.drain()
    assert offers()[0]["state"] == "review" and not case(i)["expires"]
    body = {
        "provider": "pro1",
        "id": i,
        "offer": x["offer"],
        "event": "receipt",
        "message_ref": "msg-123",
    }
    with TestClient(app) as client:
        assert client.post("/api/delivered", json=body).status_code == 403
        client.headers.update({"Authorization": "Bearer " + "r" * 40})
        for patch in [
            {"provider": "pro2"},
            {"offer": "wrong"},
            {"message_ref": "wrong"},
            {"message_ref": None},
        ]:
            assert (
                client.post("/api/delivered", json={**body, **patch}).status_code == 403
            )
        assert not case(i)["expires"]
        for event in ["receipt", "receipt", "other"]:
            result = client.post("/api/delivered", json={**body, "event": event})
            assert result.json()["expires"] == s.now() + 300
        assert offers()[0]["state"] == "delivered"
        assert len([j for j in s.view("admin")["jobs"] if j["kind"] == "expire"]) == 1
        act("pro1", "accept", i, offer=x["offer"])
        assert (
            client.post("/api/delivered", json={**body, "event": "late"}).status_code
            == 403
        )
        assert case(i)["status"] == "Confirmed" and case(i)["expires"] is None


def test_conversation_pause(db, monkeypatch):
    i = new()
    x = act("cust1", "choose", i, provider="pro1", fee=180)
    act("pro1", "accept", i, offer=x["offer"])
    r = report("I need a human")
    assert not report("What about my appointment?")["reply"]
    monkeypatch.setattr(s, "now", lambda: 1800007180)
    s.drain()
    jobs = [
        j for j in s.view("admin")["jobs"] if j["kind"] in ("confirmation", "reminder")
    ]
    assert len(jobs) == 2 and all(j["state"] == "skipped" for j in jobs)
    assert case(i)["status"] == "Confirmed"
    with pytest.raises(s.Rejected):
        act("cust1", "cancel", i)
    act("admin", "resolve", r["id"], text="Reviewed directly with customer")
    assert act("cust1", "cancel", i)["status"] == "Cancelled"


def test_kipps_customer_entry(db, monkeypatch):
    import httpx

    from backend import main

    with s.conn() as con:
        con.execute("update people set phone='919100000002' where id='cust1'")
    monkeypatch.setattr(s, "DEMO", False)
    monkeypatch.setenv("INBOUND_SECRET", "s" * 40)
    monkeypatch.setenv("TEST_NUMBERS", "919100000002")
    monkeypatch.setattr(
        main,
        "Kipps",
        lambda _: Kipps(
            "test",
            httpx.MockTransport(
                lambda req: httpx.Response(
                    200,
                    json={
                        "results": [
                            {
                                "phone_number": "919100000002",
                                "custom_fields": {
                                    "gs_language": "Bengali",
                                    "gs_id": FAN,
                                },
                            }
                        ]
                    },
                )
            ),
        ),
    )
    with TestClient(app) as client:
        body = {
            "sender": "919100000002",
            "action": "report",
            "text": "আবার একই সমস্যা হচ্ছে",
            "event": "a",
        }
        assert client.post("/api/kipps", json=body).status_code == 403
        client.headers.update({"Authorization": "Bearer " + "s" * 40})
        q = client.post("/api/kipps", json=body).json()
        assert len(q["choices"]) == 2
        result = client.post(
            "/api/kipps", json={**body, "text": "Abar jol porchhe", "event": "b"}
        ).json()
        assert (
            result["id"] == TAP
            and result["status"] == "Covered"
            and result["language"] == "Banglish"
        )
        assert case(FAN)["reported"] is None


def test_repeat_after_revisit_through_intake(db):
    assert report("The tap is leaking")["id"] == TAP
    c = act("cust1", "revisit", TAP, at=s.now() + 3700)
    for op in ("accept", "start", "complete"):
        act("pro1", op, TAP, offer=c["offer"])
    assert report("The same tap is leaking")["priority"] == "P1"
    assert len(offers()) == 1


def test_multiple_taps(db):
    with s.conn() as con:
        extra = s.fresh(
            "GS-TEST",
            "cust1",
            "Plumbing",
            "721636",
            "Bathroom tap leaking",
            s.now() - 10000,
            "English",
        )
        extra.update(completed=s.now() - 3600, status="Check outcome")
        s.persist(con, extra)
    q = report("The tap leaks again")
    assert len(q["choices"]) == 2 and not offers()
    assert report("Kitchen tap")["id"] == TAP and not case("GS-TEST")["reported"]


def test_unknown_contact(db):
    with s.conn() as con:
        con.execute(
            "insert into people (id,role,name) values('first','customer','First visit')"
        )
    q = report("Bathroom tap is leaking", user="first")
    assert q["status"] == "Clarify" and not q["choices"]
    r = report("721636", user="first")
    assert r["status"] == "Choose provider" and r["pin"] == "721636" and not offers()


def test_cannot_use_old_clarification_for_new_fault(db):
    report("Same problem again")
    with pytest.raises(s.Rejected):
        report("Bathroom tap leaking", choice=TAP)
    assert not case(TAP)["reported"]
    assert report("Bathroom tap leaking")["status"] == "Choose provider"
    assert not case(TAP)["reported"] and not offers()


def test_preflight_reads_only():
    import httpx

    from backend.kipps import preflight

    def receive(req):
        assert req.method == "GET"
        if req.url.path.endswith("agents/"):
            return httpx.Response(200, json=[{"id": "agent"}])
        if req.url.path.endswith("templates/"):
            return httpx.Response(200, json=[{"name": "offer"}])
        return httpx.Response(200, json={"results": []})

    client = Kipps("test", httpx.MockTransport(receive))
    checks = preflight(
        client, "agent", {"offer": {"name": "offer"}, "reminder": {"name": "missing"}}
    )
    assert checks == {
        "configured_agent_visible": True,
        "contacts_readable": True,
        "templates_visible": 1,
        "configured_templates_missing": 1,
    }


def test_lookup_outage_and_stale_approval(db, monkeypatch):
    import httpx

    from backend import main

    i = new()
    with pytest.raises(s.Rejected):
        act("cust1", "choose", i, provider="pro1", fee=180, at=s.now() + 50000)
    monkeypatch.setattr(s, "DEMO", False)
    monkeypatch.setenv("INBOUND_SECRET", "s" * 40)
    monkeypatch.setenv("TEST_NUMBERS", "919100000002")
    monkeypatch.setattr(
        main,
        "Kipps",
        lambda _: Kipps("test", httpx.MockTransport(lambda req: httpx.Response(503))),
    )
    with TestClient(app) as client:
        body = {
            "sender": "919100000002",
            "action": "report",
            "text": "My tap leaks again",
            "event": "a",
        }
        client.headers.update({"Authorization": "Bearer " + "s" * 40})
        assert client.post("/api/kipps", json=body).status_code == 503
    assert not offers() and not case(TAP)["reported"]


def test_allowlisted_plus_format(monkeypatch):
    from backend.kipps import enabled_numbers, international_number

    monkeypatch.setenv(
        "TEST_NUMBERS", "+919100000001, 919100000002 ,+919100000001,wrong919100000003"
    )
    assert enabled_numbers() == {"919100000001", "919100000002"}
    assert international_number(" +919100000001 ") == "919100000001"
    assert international_number("prefix919100000001") == ""
    assert international_number(None) == ""


def test_readiness_unlinked_keeps_contacts_result():
    import httpx

    from backend.kipps import preflight

    def receive(req):
        assert req.method == "GET"
        if req.url.path.endswith("/agents/"):
            return httpx.Response(200, json=[])
        if req.url.path.endswith("/templates/"):
            return httpx.Response(
                400, json={"error": "No WhatsApp number linked to this agent."}
            )
        return httpx.Response(200, json={"results": []})

    api = Kipps("test", httpx.MockTransport(receive))
    checks = preflight(api, "agent", {})
    assert checks["contacts_readable"]
    assert checks["configured_agent_visible"] is False
    assert checks["templates_visible"] is None
    assert checks["template_error"] == "No WhatsApp number linked to this agent."


def test_preflight_redacts_unexpected_errors():
    import httpx

    from backend.kipps import preflight

    api = Kipps(
        "test",
        httpx.MockTransport(
            lambda _: httpx.Response(403, json={"error": "private-identifier"})
        ),
    )
    checks = preflight(api, "agent", {})
    assert "private-identifier" not in str(checks)
    assert checks["contacts_readable"] is False
    assert checks["agent_error"] == "HTTP 403"
