"""Customer-first complaint routing. No user-supplied timestamps or implicit dispatch."""

import re
import secrets
from datetime import datetime, timedelta, timezone

from psycopg.types.json import Jsonb

from . import service as s
from .language import LANGS, intent, language

ROOMS = {
    "kitchen": r"\bkitchen\b|রান্নাঘর|रसोई|किचन|rannaghor|rasoi",
    "bathroom": r"bath\s*room|washroom|বাথরুম|স্নানঘর|बाथरूम|स्नानघर",
    "bedroom": r"bed\s*room|শোবার|बेडरूम",
}
FIXTURES = {
    "tap": r"\b(tap|faucet|kol|nal)\b|কল(?:টা|ের)?|নল|नल",
    "fan": r"\b(fan|pankha|pakha)\b|পাখা|ফ্যান|पंखा|फैन",
    "pipe": r"pipe|পাইপ|पाइप",
    "drain": r"drain|basin|ড্রেন|नाली",
    "light": r"\blight\b|bulb|বাতি|बल्ब",
    "socket": r"socket|switchboard|সুইচ|स्विच",
}
FAULTS = {
    "leaking": r"leak|drip|টপক|পড়ছে|পড়ছে|টপটপ|টপকা|टपक|रिस|porchhe|porche|tapak",
    "stopped": r"stopp?ed|not working|won['’]?t start|cholchhe na|nahi chal|চলছে না|नहीं चल|বন্ধ|बंद",
    "blocked": r"block|clog|জ্যাম|जाम",
    "flickers": r"flicker|ঝিলমিল|झिलमिल",
    "noisy": r"nois|buzz|শব্দ|आवाज़|awaz|sound",
    "broken": r"broken|broke|ভাঙা|टूट",
}
DANGER = r"স্পার্ক|ধোঁয়া|শক|चिंगारी|करंट|धुआँ|⚡|aag lagi"
WATER = {"tap", "pipe", "drain"}
CLOSED_REPAIR = {
    "Check outcome",
    "Resolved",
    "Awaiting feedback",
    "Review coverage",
    "Covered",
}
QUESTIONS = [
    "Which repair is this about, or is it a new problem?",
    "किस मरम्मत की बात कर रहे हैं या यह नई समस्या है?",
    "কোন মেরামতের কথা বলছেন, নাকি এটা নতুন সমস্যা?",
    "Kaunsa repair tha, ya ye nayi problem hai?",
    "Kon repair er kotha bolchhen, naki eta notun samasya?",
]
NEW = [
    "This is a separate repair. Earlier guarantees stay unchanged. Approve a visit only if the quote works for you.",
    "यह अलग मरम्मत है। पुरानी गारंटी सुरक्षित है। शुल्क देखकर ही विज़िट मंज़ूर करें।",
    "এটা আলাদা কাজ। আগের গ্যারান্টি বদলাবে না। খরচ দেখে ভিজিট অনুমোদন করুন।",
    "Ye alag repair hai. Pehli guarantee same hai. Fee dekh kar visit approve karein.",
    "Eta alada kaj. Ager guarantee eki ache. Fee dekhe visit approve korun.",
]
ASK_PIN = [
    "Please share the service PIN.",
    "कृपया पिन कोड बताएं।",
    "পিন কোড বলুন।",
    "PIN code batayein.",
    "PIN code bolun.",
]
LABELS = {
    "tap": ["Tap", "नल", "কল", "Nal", "Kol"],
    "fan": ["Fan", "पंखा", "পাখা", "Pankha", "Pakha"],
}


def word(variants, lang):
    return variants[LANGS.index(lang)]


def clues(text):
    return tuple(
        {k for k, pattern in group.items() if re.search(pattern, text.lower())}
        for group in (ROOMS, FIXTURES, FAULTS)
    )


def issue_part(text):
    # A contrast such as "the kitchen is fine, but the bathroom tap leaks".
    parts = re.split(r"[,।;]|\b(?:but|lekin|kintu)\b|কিন্তু|लेकिन", text.lower())
    if (
        len(parts) > 1
        and re.search(r"fine|fixed|works|thik|theek|ठीक|ঠিক", parts[0])
        and not re.search(r"not |nahi|নয়|नहीं", parts[0])
    ):
        return parts[-1].strip()
    return text.strip()


def match(text, candidates, pending):
    rooms, fixtures, faults = clues(text)
    if any(len(v) > 1 for v in (rooms, fixtures, faults)):
        return "ask", candidates
    fixture = next(iter(fixtures), None)
    if (
        len(fixtures) == 1
        and faults
        and (
            (fixture in WATER and faults & {"stopped", "flickers"})
            or (fixture not in WATER and faults & {"leaking", "blocked"})
        )
    ):
        return "review", []
    if not fixture and not faults and not rooms:
        if (
            len(candidates) == 1
            and intent(text) == "again"
            and re.search(r"same|again|ফের|আবার|फिर|phir|abar|still", text.lower())
        ):
            return "same", candidates
        return "ask", candidates
    matches = []
    uncertain = False
    for c in candidates:
        old_room, old_fixture, old_fault = clues(c["issue"])
        if (
            (fixtures and old_fixture and fixtures.isdisjoint(old_fixture))
            or (rooms and old_room and rooms.isdisjoint(old_room))
            or (faults and old_fault and faults.isdisjoint(old_fault))
        ):
            continue
        if (
            (fixtures and not old_fixture)
            or (rooms and not old_room)
            or (faults and not old_fault)
        ):
            uncertain = True
        matches.append(c)
    if matches:
        if intent(text) == "unclear":
            return "review", matches
        if (
            len(matches) == 1
            and not uncertain
            and (faults or pending or intent(text) == "again")
        ):
            return "same", matches
        return "ask", matches
    if fixture and faults:
        return "new", []
    return "ask", candidates


def answer(db, c, persons, reply):
    return {
        **{
            key: c[key]
            for key in (
                "id",
                "status",
                "priority",
                "language",
                "issue",
                "at",
                "hours",
                "reported",
                "completed",
                "trade",
                "pin",
            )
        },
        "assign_human": c["paused"],
        "reply": reply,
        "options": s.options(db, c, persons),
    }


def route(db, actor, x, persons):
    raw = x.get("text")
    s.require(
        isinstance(raw, str) and 0 < len(raw.strip()) <= 600,
        "Send the original complaint",
    )
    text = raw.strip()
    t = s.now()
    history = [
        r["data"]
        for r in db.execute(
            "select data from cases where customer=%s order by (data->>'updated')::bigint desc,id",
            (actor,),
        )
    ]
    row = db.execute(
        "select data from pending_reports where actor=%s", (actor,)
    ).fetchone()
    pending = row["data"] if row else None
    lang = language(text.lower(), x.get("language") or persons[actor]["language"])
    s.require(lang in LANGS)
    risk = intent(text)
    if re.search(DANGER, text, re.IGNORECASE) or x.get("intent") == "danger":
        risk = "danger"
    elif risk not in ("danger", "dispute", "human") and x.get("intent") in (
        "dispute",
        "human",
        "unclear",
    ):
        risk = x["intent"]
    hold = s.held(db, actor)
    if hold:
        s.chat(hold, "customer", text)
        if risk == "danger":
            s.escalate(db, hold, "P0", "Immediate safety concern")
        s.persist(db, hold)
        return answer(db, hold, persons, "")
    first = pending["reported"] if pending else t
    candidates = [
        c
        for c in history
        if c["completed"]
        and c["status"] in CLOSED_REPAIR
        and c["completed"] <= first
        and (not pending or c["id"] in pending["ids"])
    ]
    messages = pending["messages"] if pending else []
    clean = issue_part(text)
    mode, matched = match(clean, candidates, pending)
    choice = x.get("choice")
    if risk in ("danger", "human", "dispute"):
        mode = "review"
        matched = (
            [c for c in history if c["status"] == "Review coverage"]
            if risk == "dispute"
            else []
        )
    elif choice:
        selected = [c for c in candidates if c["id"] == choice]
        s.require(
            pending and selected and selected[0] in matched,
            "Choose a current repair from this conversation",
        )
        mode, matched = "same", selected
    elif pending and pending.get("issue"):
        mode, clean = "new", pending["issue"]
    elif risk == "unclear" and mode != "new":
        mode = "review"
    if mode == "ask" and (pending or not matched):
        mode = "review"
        if not pending or not any(clues(clean)):
            matched = []
    pin = x.get("pin")
    pins = {c["pin"] for c in history if c.get("pin")}
    if not pin and len(pins) == 1:
        pin = next(iter(pins))
    if pending and pending.get("issue") and re.fullmatch("[1-9][0-9]{5}", text):
        pin = text
    if mode == "new" and not pin:
        mode = "pin" if not (pending and pending.get("issue")) else "review"
    if mode in ("ask", "pin"):
        labels = []
        for c in matched:
            fixture = next(iter(clues(c["issue"])[1]), "")
            label = word(LABELS[fixture], lang) if fixture in LABELS else c["issue"]
            labels.append({"id": c["id"], "label": label, "issue": c["issue"]})
        if len({r["label"] for r in labels}) != len(labels):
            for r in labels:
                r["label"] = r["issue"] + " · " + r["id"]
        question = word(QUESTIONS if mode == "ask" else ASK_PIN, lang)
        if labels:
            question += "  " + " / ".join(r["label"] for r in labels)
        data = dict(
            event=pending["event"] if pending else x["event"],
            reported=first,
            language=lang,
            ids=[c["id"] for c in matched],
            messages=messages,
            choices=labels,
            issue=clean if mode == "pin" else None,
        )
        s.chat(data, "customer", text)
        s.chat(data, "agent", question)
        db.execute(
            "insert into pending_reports values(%s,%s) on conflict(actor) do update set data=excluded.data",
            (actor, Jsonb(data)),
        )
        s.preference(db, actor, lang)
        return dict(
            status="Clarify",
            language=lang,
            choices=labels,
            reply=question,
            assign_human=False,
        )
    db.execute("delete from pending_reports where actor=%s", (actor,))
    if mode == "new":
        s.require(
            isinstance(pin, str) and re.fullmatch("[1-9][0-9]{5}", pin), "Invalid PIN"
        )
        rooms, fixtures, faults = clues(clean)
        trade = "Plumbing" if fixtures & WATER else "Electrical"
        at = x.get("at") or ((t + 3599) // 3600 + 2) * 3600
        s.require(isinstance(at, int) and at > t, "Choose a future time")
        title = " ".join(
            v
            for v in [next(iter(rooms), ""), next(iter(fixtures)), next(iter(faults))]
            if v
        ).capitalize()
        c = s.fresh(
            "GS-" + secrets.token_hex(3).upper(), actor, trade, pin, title, at, lang
        )
        c.update(
            quoted=True,
            messages=messages,
            decision="Separate job · original guarantees preserved",
        )
        s.persist(db, c)
        s.chat(c, "customer", text)
        s.event(
            db,
            c,
            actor,
            "Separate quote requested",
            title + " · earlier repairs unchanged",
        )
        available = s.options(db, c, persons)
        msg = word(NEW, lang)
        if available:
            visit = datetime.fromtimestamp(
                at, timezone(timedelta(hours=5, minutes=30))
            ).strftime("%d %b, %I:%M %p IST")
            msg += (
                " "
                + visit
                + " · "
                + " / ".join(f"{p['name']} ₹{p['fee']}" for p in available[:2])
            )
        else:
            c["status"] = "Reschedule"
            msg += " " + s.reply(c, "alternatives")
        s.chat(c, "agent", msg)
    elif mode == "review":
        if len(matched) == 1:
            c = matched[0]
        else:
            c = s.fresh(
                "GS-" + secrets.token_hex(3).upper(),
                actor,
                "Plumbing",
                "",
                "Support request",
                t,
                lang,
            )
            c.update(trade="Support", at=None, hours=None)
            s.persist(db, c)
        c.update(language=lang, reported=c["reported"] or first)
        c["messages"].extend(messages)
        s.chat(c, "customer", text)
        priority, reason = {
            "danger": ("P0", "Immediate safety concern"),
            "human": ("P3", "Customer requested a person"),
            "dispute": ("P2", "Disputed charge"),
        }.get(risk, ("P2", "Coverage requires review"))
        s.escalate(db, c, priority, reason)
    else:
        c = matched[0]
        c.update(
            reported=c["reported"] or first,
            decision="Customer clarified" if pending else "Matched from repair history",
        )
        c["messages"].extend(messages)
        s.event(db, c, actor, c["decision"], c["issue"] + " · " + lang)
        s.transition(
            db,
            c,
            actor,
            dict(action="message", text=text, language=lang, intent="again"),
            persons,
        )
        if not c["paused"]:
            elapsed = (c["reported"] - c["completed"]) // 60
            cost = " · ₹0" if c["status"] == "Covered" else ""
            c["messages"][-1]["text"] = (
                f"{c['issue']} · {elapsed // 60}h {elapsed % 60:02}m / {c['hours']}h{cost}. "
                + c["messages"][-1]["text"]
            )
    s.sync(db, c, True)
    return answer(db, c, persons, c["messages"][-1]["text"])


def report(actor, x):
    with s.conn() as db:
        s.lock(db)
        persons = s.people(db)
        s.require(
            actor in persons and persons[actor]["role"] == "customer",
            "Customer required",
        )
        eid = x.get("event")
        s.require(isinstance(eid, str) and 0 < len(eid) <= 150, "Missing event ID")
        seen = db.execute(
            "select answer from receipts where actor=%s and event=%s", (actor, eid)
        ).fetchone()
        if seen:
            s.require(seen["answer"], "Event already recorded")
            return seen["answer"]
        result = route(db, actor, x, persons)
        db.execute(
            "insert into receipts(actor,event,case_id,answer) values(%s,%s,%s,%s)",
            (actor, eid, result.get("id"), Jsonb(result)),
        )
        return result
