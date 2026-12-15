import uuid
from concurrent.futures import ThreadPoolExecutor
import pytest
from backend import service as s
from backend.kipps import Kipps
from fastapi.testclient import TestClient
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
