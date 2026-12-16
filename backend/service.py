import json
import os
import re
import secrets
import time
from contextlib import contextmanager
from pathlib import Path

import httpx
import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .kipps import Kipps, enabled_numbers, international_number, message_reference
from .language import LANGS, intent, language, reply

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
DEMO = os.getenv("DEMO_MODE", "false").lower() == "true"
SCHEMA = "gharsathi_demo_v2" if DEMO else "gharsathi"
LIMITS = {"Plumbing": 72, "Electrical": 48}
TERMINAL = {"Cancelled", "Resolved"}


class Rejected(ValueError):
    pass


def require(condition, message="Action unavailable"):
    if not condition:
        raise Rejected(message)


def now():
    return int(time.time())


def covered(done, hours, report, used):
    return not used and 0 <= report - done <= hours * 3600


@contextmanager
def conn():
    with psycopg.connect(
        os.environ["DATABASE_URL"], row_factory=dict_row, connect_timeout=4
    ) as db:
        db.execute("SET search_path TO " + SCHEMA)
        yield db


def lock(db):
    # Keep transitions short. A single serialization point is sufficient for a small pilot.
    db.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (SCHEMA,))


def people(db):
    return {r["id"]: r for r in db.execute("select * from people order by id")}


def persist(db, c):
    db.execute(
        "insert into cases values(%s,%s,%s) on conflict(id) do update set data=excluded.data",
        (c["id"], c["customer"], Jsonb(c)),
    )


def event(db, c, actor, title, detail="", stamp=None):
    db.execute(
        "insert into events(case_id,stamp,actor,title,detail) values(%s,%s,%s,%s,%s)",
        (c["id"], stamp or now(), actor, title, detail),
    )


def job(db, c, kind, due=None):
    key = (
        c["id"] + "-" + str(c["version"] if kind == "sync" else c["offer"]) + "-" + kind
    )
    db.execute(
        "insert into jobs(case_id,kind,due,ref,note) values(%s,%s,%s,%s,%s) on conflict do nothing",
        (
            c["id"],
            kind,
            due or now(),
            key,
            "|".join(str(c[k]) for k in ("provider", "offer", "at"))
            if kind == "cancellation"
            else "",
        ),
    )


def chat(c, side, text):
    c["messages"].append(dict(side=side, text=text, stamp=now()))


def fresh(i, user, trade, pin, issue, at, lang):
    return dict(
        id=i,
        customer=user,
        trade=trade,
        pin=pin,
        issue=issue,
        at=at,
        language=lang,
        version=1,
        status="Choose provider",
        provider=None,
        offer=None,
        tried=[],
        completed=None,
        expires=None,
        hours=LIMITS[trade],
        used=False,
        revisit=False,
        messages=[],
        priority=None,
        ticket=None,
        reported=None,
        updated=now(),
        rating=None,
        fee=None,
        paused=False,
    )


def providers():
    for idx, (name, trade, fee, rating) in enumerate(
        [
            ("Arjun Das", "Plumbing", 180, 4.9),
            ("Kabir Roy", "Plumbing", 150, 4.7),
            ("Ravi Pal", "Electrical", 150, 4.9),
            ("Amit Sen", "Electrical", 120, 4.8),
            ("Demo Offline", "Electrical", 110, 4.4),
            ("Outside Area", "Plumbing", 110, 4.2),
        ],
        1,
    ):
        yield dict(
            id="pro" + str(idx),
            name=name,
            role="provider",
            profile=dict(
                trade=trade,
                fee=fee,
                rating=rating,
                verified=idx != 5,
                pins=["700001"] if idx == 6 else ["721636", "700001", "700019"],
                available=idx != 5,
            ),
        )


def seed(db):
    names = [
        "Ananya Sen",
        "Rohan Das",
        "Meera Roy",
        "Arif Khan",
        "Aniket Bose",
        "Nisha Paul",
        "Dev Patel",
        "Tara Dey",
    ]
    for p in [
        *providers(),
        *[
            dict(id=f"cust{i + 1}", name=name, role="customer", profile={})
            for i, name in enumerate(names)
        ],
    ]:
        db.execute(
            "insert into people(id,role,name,profile) values(%s,%s,%s,%s)",
            (p["id"], p["role"], p["name"], Jsonb(p["profile"])),
        )
    for n, (issue, status, pro, h, lang) in enumerate(
        [
            ("Kitchen tap leaking", "Check outcome", 1, 60, "Bengali"),
            ("Ceiling fan stopped", "Check outcome", 3, 60, "English"),
            ("Bathroom drain blocked", "Covered", 2, 23, "Hindi"),
            ("Switchboard repair", "Escalated", 4, 53, "English"),
            ("Water pipe leaking", "Resolved", 1, 18, "Banglish"),
            ("Bedroom light flickers", "Resolved", 3, 45, "Hinglish"),
            ("Basin drain clogged", "Check outcome", 2, 75, "English"),
            ("Power socket repair", "Resolved", 4, 29, "English"),
            ("Ceiling fan stopped", "Check outcome", 3, 60, "Bengali"),
        ]
    ):
        done = now() - h * 3600
        c = fresh(
            "GS-" + str(1024 + n),
            "cust1" if n == 8 else "cust" + str(n + 1),
            "Plumbing" if pro < 3 else "Electrical",
            "721636",
            issue,
            done - 3600,
            lang,
        )
        c.update(
            provider="pro" + str(pro),
            completed=done,
            status=status,
            offer="sample" + str(n),
            fee=[180, 150, 150, 120][pro - 1],
            updated=now() - n * 680,
        )
        if status == "Escalated":
            c.update(
                priority="P2",
                ticket="Awaiting assignment",
                paused=True,
                reason="Disputed charge",
                reported=now() - n * 680,
            )
        if status == "Covered":
            c["reported"] = now() - n * 680
        if status == "Resolved":
            c["rating"] = 5
        c["messages"] = [
            dict(
                side="customer",
                text="আমার রান্নাঘরের কল থেকে জল পড়ছে।" if n == 0 else issue,
                stamp=done - 7200,
            ),
            dict(side="agent", text=reply(c, "Check outcome"), stamp=done),
        ]
        if status == "Covered":
            chat(c, "agent", reply(c))
        if status == "Resolved":
            chat(c, "customer", "Fixed, thank you!")
        if status == "Escalated":
            chat(c, "customer", "Could you check this charge?")
        persist(db, c)
        db.execute("update people set language=%s where id=%s", (lang, c["customer"]))
        for offset, actor, title, detail in [
            (-7200, c["customer"], "Request saved", issue + " · " + lang),
            (-7000, c["provider"], "Booking accepted", "Visit fee ₹" + str(c["fee"])),
            (
                0,
                c["provider"],
                "Visit completed",
                str(c["hours"]) + "h guarantee started",
            ),
            (30, "worker", "Follow-up sent", "Asked customer to confirm the repair"),
        ]:
            event(db, c, actor, title, detail, done + offset)
        if status != "Check outcome":
            event(
                db,
                c,
                "agent",
                status,
                c.get("reason", "Customer response recorded"),
                c["updated"],
            )


def init(reset=False):
    with conn() as db:
        lock(db)
        db.execute("create schema if not exists " + SCHEMA)
        db.execute(Path(__file__).with_name("schema.sql").read_text())
        if reset:
            require(DEMO)
            db.execute(
                "truncate pending_reports,slots,receipts,jobs,events,cases,people restart identity"
            )
        if DEMO and not db.execute("select 1 from people limit 1").fetchone():
            seed(db)
        if not DEMO:
            for p in json.loads(os.getenv("PROVIDERS", "[]")):
                p["phone"] = international_number(p.get("phone"))
                require(p["phone"], "Provider needs an international phone number")
                db.execute(
                    "insert into people(id,role,name,phone,profile) values(%s,'provider',%s,%s,%s) on conflict(id) do update set profile=excluded.profile,name=excluded.name,phone=excluded.phone",
                    (p["id"], p["name"], p["phone"], Jsonb(p["profile"])),
                )


def options(db, c, persons):
    if c["status"] not in (
        "Choose provider",
        "Choose replacement",
        "Covered",
        "Reschedule",
    ):
        return []
    rows = []
    for p in persons.values():
        a = p["profile"]
        if (
            p["role"] != "provider"
            or p["id"] in c["tried"]
            or a["trade"] != c["trade"]
            or c["pin"] not in a["pins"]
            or not a["verified"]
            or not a["available"]
        ):
            continue
        if (
            c["status"] != "Covered"
            and db.execute(
                "select 1 from slots where provider=%s and abs(starts-%s)<3600",
                (p["id"], c["at"]),
            ).fetchone()
        ):
            continue
        rows.append(
            dict(
                id=p["id"],
                name=p["name"],
                rating=a["rating"],
                fee=0 if c["revisit"] else a["fee"],
            )
        )
    return sorted(rows, key=lambda p: (-p["rating"], p["fee"], p["id"]))


def read(db, i):
    result = db.execute("select data from cases where id=%s", (i,)).fetchone()
    require(result, "Unknown request")
    return result["data"]


def view(actor):
    with conn() as db:
        persons = people(db)
        admin = actor == "admin"
        require(admin or actor in persons, "Unknown account")
        result = []
        for row in db.execute(
            "select data from cases order by (data->>'updated')::bigint desc,id"
        ):
            c = row["data"]
            if not admin and actor not in (c["provider"], c["customer"]):
                continue
            provider = actor == c["provider"]
            c.update(
                name=persons[c["customer"]]["name"],
                professional=persons.get(c["provider"], {}).get("name"),
                options=[] if provider else options(db, c, persons),
            )
            if provider:
                c = {
                    k: c[k]
                    for k in (
                        "id",
                        "name",
                        "issue",
                        "trade",
                        "pin",
                        "fee",
                        "at",
                        "offer",
                        "provider",
                        "status",
                        "revisit",
                        "expires",
                        "professional",
                        "updated",
                    )
                }
            elif admin:
                c["events"] = db.execute(
                    "select stamp,actor,title,detail from events where case_id=%s order by seq desc",
                    (c["id"],),
                ).fetchall()
            result.append(c)
        return dict(
            cases=result,
            demo=DEMO,
            clock=now(),
            actor=actor,
            people=[
                {k: p[k] for k in ("id", "name", "role", "language")}
                for p in persons.values()
            ]
            if admin or DEMO
            else [],
            questions={
                r["actor"]: r["data"]
                for r in db.execute("select * from pending_reports")
            }
            if admin and DEMO
            else {},
            jobs=db.execute("select * from jobs order by id desc limit 120").fetchall()
            if admin
            else [],
        )


def escalate(db, c, priority, why):
    if c["paused"] and c["priority"] <= priority:
        return
    c.update(
        priority=priority,
        ticket="Awaiting assignment",
        reason=why,
        paused=True,
        status="Escalated",
    )
    event(db, c, "agent", "Human support requested", priority + " · " + why)
    chat(c, "agent", reply(c))


def transition(db, c, a, x, persons):
    op = x["action"]
    state = c["status"]
    i = c["id"]
    t = now()
    customer = a == c["customer"]
    admin = a == "admin"

    def log(title, detail=""):
        event(db, c, a, title, detail)

    if op in ("reply", "resolve", "assign"):
        require(admin and c["paused"])
        note = x.get("text", "").strip()
        if op == "resolve":
            require(
                note and (DEMO or x.get("released") is True),
                "Confirm Inbox release and add the outcome first",
            )
            c.update(status="Resolved", ticket="Resolved", paused=False)
            db.execute("delete from slots where case_id=%s", (i,))
            log("Ticket resolved", note)
        else:
            if op == "reply":
                require(DEMO and note)
                chat(c, "operator", note)
            c.update(ticket="In review")
            log("Operator replied" if op == "reply" else "Operator assigned", "Inbox")
        return
    if op in ("accept", "decline", "start", "complete", "delivered"):
        require(
            a == c["provider"] and not c["paused"] and x.get("offer") == c["offer"],
            "Stale or unauthorized offer",
        )
        if op == "accept" and state == "Confirmed":
            return
        if op in ("accept", "decline", "delivered"):
            require(
                state == "Pending"
                and (not c["expires"] or c["expires"] > t)
                and c["at"] > t,
                "Offer expired",
            )
            if op == "delivered":
                if not DEMO:
                    receipt = x.get("message_ref")
                    require(
                        isinstance(receipt, str) and receipt,
                        "Missing message reference",
                    )
                    row = db.execute(
                        "update jobs set state='delivered',note='' where ref=%s and message_ref=%s and state in ('submitted','review','delivered') returning id",
                        (f"{i}-{c['offer']}-offer", receipt),
                    ).fetchone()
                    require(row, "Unmatched receipt")
                delivered(db, c)
                return
            c["expires"] = None
            db.execute(
                "update jobs set state='answered',note='Provider responded' where ref=%s and state in ('review','submitted')",
                (f"{i}-{c['offer']}-offer",),
            )
            if op == "decline":
                expire(db, c, "Provider declined")
                return
            require(
                not db.execute(
                    "select 1 from slots where provider=%s and abs(starts-%s)<3600",
                    (a, c["at"]),
                ).fetchone(),
                "Slot unavailable",
            )
            db.execute("insert into slots values(%s,%s,%s)", (a, c["at"], i))
            c["status"] = "Confirmed"
            log("Booking accepted", persons[a]["name"])
            job(db, c, "confirmation")
            due = c["at"] - (30 if DEMO else 1800)
            if due > t:
                job(db, c, "reminder", due)
        elif op == "start":
            require(state == "Confirmed")
            c["status"] = "In progress"
            log("Visit started")
        else:
            require(state == "In progress")
            if c["revisit"]:
                c["used"] = True
            else:
                c["completed"] = t
            c["status"] = "Check outcome"
            db.execute("delete from slots where case_id=%s", (i,))
            log(
                "Return visit completed" if c["revisit"] else "Visit completed",
                "Customer confirmation pending",
            )
            job(db, c, "followup")
        return
    require(customer, "Only the customer can do this")
    if op == "message":
        text = x.get("text", "").strip()
        require(text and len(text) <= 600)
        chat(c, "customer", text)
        c["language"] = x.get("language") or language(text.lower(), c["language"])
        detected = intent(text)
        reason = (
            detected
            if detected in ("danger", "human", "dispute", "unclear")
            else x.get("intent") or detected
        )
        if reason == "danger":
            escalate(db, c, "P0", "Immediate safety concern")
            return
        if c["paused"]:
            return
        if reason in ("dispute", "human", "unclear"):
            escalate(
                db,
                c,
                "P3" if reason == "human" else "P2",
                {
                    "human": "Customer requested a person",
                    "dispute": "Disputed charge",
                    "unclear": "Coverage requires review",
                }[reason],
            )
            return
        if reason == "fixed" and state == "Check outcome":
            c["status"] = "Awaiting feedback"
            log("Resolution confirmed", "Customer verified the repair")
        elif (
            reason == "again"
            and c["completed"]
            and state
            in (
                "Check outcome",
                "Resolved",
                "Awaiting feedback",
                "Review coverage",
                "Covered",
            )
        ):
            c["reported"] = c["reported"] or t
            if c["used"]:
                escalate(db, c, "P1", "Repair failed after revisit")
                return
            ok = covered(c["completed"], c["hours"], c["reported"], c["used"])
            c["status"] = "Covered" if ok else "Review coverage"
            log(
                "Free revisit eligible" if ok else "Guarantee expired",
                f"{(c['reported'] - c['completed']) / 3600:.1f}h elapsed · {c['hours']}h cover · same fault",
            )
        else:
            c["unclear"] = c.get("unclear", 0) + 1
            if c["unclear"] >= 2:
                escalate(db, c, "P2", "Needs clarification")
            else:
                chat(c, "agent", reply(c, "unknown"))
            return
        c["unclear"] = 0
        chat(c, "agent", reply(c))
        return
    require(not c["paused"])
    if op == "human":
        escalate(db, c, "P3", "Customer requested a person")
        return
    if op == "rate":
        require(state == "Awaiting feedback" and x.get("rating") in range(1, 6))
        c["rating"] = x["rating"]
        log("Feedback received", str(c["rating"]) + "/5")
        if c["rating"] < 3:
            escalate(db, c, "P2", "Low service rating")
        else:
            c["status"] = "Resolved"
            chat(c, "agent", reply(c))
        return
    if op == "cancel":
        require(
            state
            in (
                "Pending",
                "Choose provider",
                "Choose replacement",
                "Confirmed",
                "Reschedule",
            )
        )
        db.execute("delete from slots where case_id=%s", (i,))
        c.update(status="Cancelled", expires=None)
        log("Booking cancelled")
        if c["provider"]:
            job(db, c, "cancellation")
        # A cancelled return visit does not consume the customer's entitlement.
        if c["revisit"] and not c["used"]:
            c.update(
                status="Covered",
                tried=[],
                provider=c.get("original_provider"),
                revisit=False,
            )
        return
    if op in ("reschedule", "revisit"):
        require(isinstance(x.get("at"), int) and x["at"] > t, "Choose a future time")
        if op == "revisit":
            require(state == "Covered" and not c["used"])
            c["original_provider"] = c["provider"]
            c["revisit"] = True
            log("Revisit approved", "One free return visit · ₹0")
        else:
            require(
                state
                in ("Choose provider", "Choose replacement", "Reschedule", "Confirmed")
            )
            if state == "Confirmed":
                job(db, c, "cancellation")
            db.execute("delete from slots where case_id=%s", (i,))
            log("New time requested")
        c.update(at=x["at"], tried=[], status="Choose provider", expires=None)
        if op == "reschedule":
            c["provider"] = None
            return
        x.update(provider=c["provider"], fee=0)
    require(
        op in ("choose", "revisit")
        and c["status"] in ("Choose provider", "Choose replacement")
    )
    p = next((p for p in options(db, c, persons) if p["id"] == x.get("provider")), None)
    if not p and op == "revisit":
        c["provider"] = None
        return
    require(
        p
        and p["fee"] == x.get("fee")
        and c["at"] > t
        and x.get("at", c["at"]) == c["at"],
        "Refresh the available quotes",
    )
    c["tried"].append(p["id"])
    c.update(
        status="Pending",
        offer=secrets.token_hex(6),
        provider=p["id"],
        fee=p["fee"],
        expires=None,
    )
    log("Customer approved offer", p["name"] + " · ₹" + str(p["fee"]))
    job(db, c, "offer")


def delivered(db, c):
    if c["expires"]:
        return
    c["expires"] = min(c["at"], now() + (15 if DEMO else 300))
    job(db, c, "expire", c["expires"])
    event(db, c, "worker", "Offer delivered", "Response window opened")


def expire(db, c, reason):
    c.update(
        status="Reschedule" if len(c["tried"]) >= 2 else "Choose replacement",
        expires=None,
        provider=None,
    )
    event(db, c, "worker", reason, "Awaiting customer approval")
    job(db, c, "alternatives")


def held(db, customer):
    row = db.execute(
        "select data from cases where customer=%s and data->>'paused'='true' order by data->>'priority' limit 1",
        (customer,),
    ).fetchone()
    return row["data"] if row else None


def preference(db, actor, language):
    db.execute("update people set language=%s where id=%s", (language, actor))


def sync(db, c, customer_action=False):
    c.update(updated=now(), version=c["version"] + 1)
    persist(db, c)
    if customer_action:
        preference(db, c["customer"], c["language"])
    db.execute(
        "update people set profile=jsonb_set(profile,'{sync_ref}',%s) where id=%s",
        (Jsonb(f"{c['id']}-{c['version']}-sync"), c["customer"]),
    )
    job(db, c, "sync")


def run(actor, x):
    with conn() as db:
        lock(db)
        persons = people(db)
        require(actor in persons or actor == "admin", "Unknown account")
        eid = x.get("event")
        require(isinstance(eid, str) and eid and len(eid) <= 150, "Missing event ID")
        seen = db.execute(
            "select case_id from receipts where actor=%s and event=%s", (actor, eid)
        ).fetchone()
        if seen:
            require(seen["case_id"], "Event already recorded")
            return read(db, seen["case_id"])
        hold = held(db, actor)
        if hold:
            require(
                x["action"] == "message" and x.get("id") == hold["id"],
                "An operator is handling this conversation",
            )
        if persons.get(actor, {}).get("role") == "customer" and not hold:
            pending = db.execute(
                "select 1 from pending_reports where actor=%s", (actor,)
            ).fetchone()
            if pending:
                require(
                    x["action"] == "human"
                    or (
                        x["action"] == "message"
                        and intent(x.get("text", "")) in ("danger", "human", "dispute")
                    ),
                    "Answer the open complaint first",
                )
                db.execute("delete from pending_reports where actor=%s", (actor,))
        if x["action"] == "create":
            require(actor != "admin" and persons[actor]["role"] == "customer")
            require(
                x.get("trade") in LIMITS
                and re.fullmatch("[1-9][0-9]{5}", x.get("pin", "")),
                "Enter a service and six-digit PIN",
            )
            require(
                isinstance(x.get("at"), int)
                and now() < x["at"]
                and x.get("issue", "").strip(),
                "Enter a problem and future time",
            )
            c = fresh(
                "GS-" + secrets.token_hex(3).upper(),
                actor,
                x["trade"],
                x["pin"],
                x["issue"][:400],
                x["at"],
                x.get("language") or persons[actor]["language"],
            )
            chat(c, "customer", c["issue"])
            persist(db, c)
            event(db, c, actor, "Request saved", c["trade"] + " · " + c["language"])
            if intent(c["issue"].lower()) == "danger":
                escalate(db, c, "P0", "Immediate safety concern")
        else:
            c = read(db, x.get("id"))
            transition(db, c, actor, x, persons)
        require(c["language"] in LANGS)
        if c["status"] in ("Choose provider", "Choose replacement") and not options(
            db, c, persons
        ):
            c["status"] = "Reschedule"
        sync(db, c, actor == c["customer"] and x["action"] in ("create", "message"))
        db.execute(
            "insert into receipts(actor,event,case_id) values(%s,%s,%s)",
            (actor, eid, c["id"]),
        )
        return c


def fields(c):
    return {
        f"gs_{k}": str(c[k] if c[k] is not None else "")
        for k in (
            "id",
            "language",
            "trade",
            "pin",
            "provider",
            "status",
            "hours",
            "completed",
            "rating",
            "paused",
        )
    }


def drain(limit=60):
    """Short pilot queue. Commit a sending marker before external effects."""
    for _ in range(limit):
        with conn() as db:
            lock(db)
            db.execute(
                "update jobs set state='review',note='Check delivery before retry' where state='sending' and due<%s",
                (now() - 120,),
            )
            db.execute(
                "update jobs j set state='review',note='Receipt outstanding' from cases c where j.case_id=c.id and j.state='submitted' and j.kind='offer' and j.due<=%s and c.data->>'status'='Pending' and j.ref=c.id||'-'||(c.data->>'offer')||'-offer'",
                (now() - 110,),
            )
            j = db.execute(
                "select * from jobs where state='queued' and due<=%s order by due,id for update skip locked limit 1",
                (now(),),
            ).fetchone()
            if not j:
                return
            c = read(db, j["case_id"])
            k = j["kind"]
            persons = people(db)

            def mark(status, job_id=j["id"]):
                db.execute("update jobs set state=%s where id=%s", (status, job_id))

            valid = {
                "offer": ["Pending"],
                "expire": ["Pending"],
                "confirmation": ["Confirmed"],
                "reminder": ["Confirmed"],
                "alternatives": ["Choose replacement", "Reschedule"],
                "followup": ["Check outcome"],
            }
            if k == "sync":
                ref = persons[c["customer"]]["profile"].get("sync_ref")
                if (ref and ref != j["ref"]) or j[
                    "ref"
                ] != f"{c['id']}-{c['version']}-sync":
                    mark("skipped")
                    continue
            elif k in ("confirmation", "reminder", "alternatives", "followup") and held(
                db, c["customer"]
            ):
                mark("skipped")
                event(
                    db, c, "worker", "Automation paused", k + " held for human support"
                )
                continue
            elif c["paused"] or (
                k != "cancellation"
                and (
                    c["status"] not in valid[k]
                    or j["ref"] != f"{c['id']}-{c['offer']}-{k}"
                )
            ):
                mark("skipped")
                continue
            if k == "expire":
                if c["expires"] and c["expires"] <= now():
                    expire(db, c, "Response window expired")
                    if not options(db, c, persons):
                        c["status"] = "Reschedule"
                    sync(db, c)
                mark("done")
                continue
            if k in ("reminder", "offer") and c["at"] <= now():
                if k == "offer":
                    expire(db, c, "Time no longer available")
                    sync(db, c)
                mark("skipped")
                continue
            if DEMO:
                if k == "offer":
                    delivered(db, c)
                if k in ("confirmation", "reminder", "alternatives", "followup"):
                    msg = {
                        "confirmation": reply(c, "confirmation")
                        + " "
                        + persons.get(c["provider"], {}).get("name", "your provider"),
                        "reminder": reply(c, "reminder"),
                        "alternatives": reply(c, "alternatives"),
                        "followup": reply(c, "Check outcome"),
                    }[k]
                    chat(c, "agent", msg)
                    event(db, c, "worker", k.capitalize() + " sent", msg)
                persist(db, c)
                mark("simulated")
                continue
            db.execute(
                "update jobs set state='sending',due=%s,attempts=attempts+1 where id=%s",
                (now(), j["id"]),
            )
        # External timeouts are ambiguous. Never blindly repeat a template.
        state = "submitted"
        note = ""
        message_ref = None
        api = None
        try:
            api = Kipps(os.getenv("KIPPS_API_KEY"))
            if k == "sync":
                require(
                    persons[c["customer"]]["phone"] in enabled_numbers(),
                    "Contact not enabled",
                )
                api.save(
                    persons[c["customer"]]["phone"],
                    {**fields(c), "gs_language": persons[c["customer"]]["language"]},
                )
                state = "synced"
            else:
                if k not in ("offer", "cancellation"):
                    c["language"] = persons[c["customer"]]["language"]
                who = c["provider"] if k == "offer" else c["customer"]
                if k == "cancellation":
                    who = j["note"].split("|")[0]
                    c.update(
                        offer=j["note"].split("|")[1], at=int(j["note"].split("|")[2])
                    )
                target = persons[who]["phone"]
                require(
                    target in enabled_numbers(),
                    "Recipient not enabled",
                )
                result = api.send(target, k, c)
                message_ref = message_reference(result)
                if k == "offer":
                    note = (
                        "Awaiting verified receipt"
                        if message_ref
                        else "Missing message reference"
                    )
                    if not message_ref:
                        state = "review"
        except (ValueError, KeyError, TypeError, OSError, httpx.HTTPError) as err:
            state = "queued" if k == "sync" and j["attempts"] < 3 else "review"
            note = type(err).__name__
        finally:
            if api:
                api.client.close()
        with conn() as db:
            db.execute(
                "update jobs set state=%s,note=%s,message_ref=%s,due=%s where id=%s",
                (state, note, message_ref, now() + 10 * 2 ** j["attempts"], j["id"]),
            )
