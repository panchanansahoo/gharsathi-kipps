import React, { useEffect, useState, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  LayoutDashboard,
  MessagesSquare,
  BriefcaseBusiness,
  History,
  Search,
  RotateCcw,
  Plus,
  ArrowUpRight,
  ChevronRight,
  ShieldCheck,
  Send,
  Clock3,
  Zap,
  Droplets,
  Check,
  Headset,
  Layers3,
  CircleCheck,
  MessageCircle,
  PanelLeft,
  Radio,
  RefreshCw,
  X,
} from "lucide-react";
import "@fontsource-variable/dm-sans";
import "@fontsource-variable/manrope";
import "./style.css";
const nav = [
  ["Support desk", LayoutDashboard],
  ["Customer chat", MessagesSquare],
  ["Provider jobs", BriefcaseBusiness],
  ["Event history", History],
  ["Returning customer", MessageCircle],
];
const languages = ["English", "Bengali", "Banglish", "Hindi", "Hinglish"];
const fmt = (n) =>
  new Date(n * 1000).toLocaleString("en-IN", {
    timeZone: "Asia/Kolkata",
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
  });
const letters = (name) =>
  name
    .split(" ")
    .slice(0, 2)
    .map((w) => w[0])
    .join("");
const tone = (c) =>
  c.paused
    ? "red"
    : c.status === "Resolved"
      ? "green"
      : c.status === "Covered"
        ? "blue"
        : "gold";
const badge = (c) => (
  <span className={"badge " + tone(c)}>
    {c.paused ? c.priority + " · " : ""}
    {c.status}
  </span>
);
const trade = (c) => (
  <span className={"trade " + (c.trade === "Electrical" ? "sun" : "water")}>
    {c.trade === "Electrical" ? <Zap /> : <Droplets />}
  </span>
);
const avatar = (c) => (
  <span className={"avatar col" + (c.name.charCodeAt(1) % 5)}>
    {letters(c.name)}
  </span>
);
const future = (hours = 2) => Math.ceil(Date.now() / 3600000 + hours) * 3600;
const timeInput = () =>
  new Date((future() + 19800) * 1000).toISOString().slice(0, 16);
const text = (e) => e.target.value;
function App() {
  const [data, set] = useState(null),
    [page, go] = useState(0),
    [id, pick] = useState("GS-1024"),
    [error, warn] = useState(""),
    [busy, spin] = useState(false),
    [modal, show] = useState(""),
    [token, auth] = useState(""),
    [login, ask] = useState(false),
    [actor, role] = useState("admin"),
    [filter, filterBy] = useState("All"),
    [q, search] = useState(""),
    [mobile, toggle] = useState(false);
  const counter = useRef(0);
  async function api(path, body, who = actor) {
    let r = await fetch("/api/" + path + "?actor=" + encodeURIComponent(who), {
      method: body ? "POST" : "GET",
      headers: {
        "Content-Type": "application/json",
        Authorization: "Bearer " + token,
      },
      body: body ? JSON.stringify(body) : undefined,
    });
    if (r.status === 401) ask(true);
    let v = await r.json();
    if (!r.ok) throw Error(v.detail || "Please retry");
    return v;
  }
  async function load() {
    const n = ++counter.current;
    try {
      let d = await api("state");
      if (n === counter.current) {
        set(d);
        ask(false);
        if (!d.demo && d.actor !== "admin") {
          go(2);
          role(d.actor);
        }
      }
    } catch (e) {
      warn(e.message);
    }
  }
  useEffect(() => {
    load();
    let h = setInterval(load, 2800);
    return () => clearInterval(h);
  }, [actor, token]);
  const rows = data?.cases || [],
    c = rows.find((x) => x.id === id) || rows[0],
    demo = data?.demo;
  const admin = actor === "admin";
  const people = data?.people || [];
  const [pro, setPro] = useState("pro1");
  const [client, setClient] = useState("cust1");
  function select(i) {
    pick(i);
    if (i) {
      let r = rows.find((z) => z.id === i);
      if (r) {
        setClient(r.customer);
        if (r.provider) setPro(r.provider);
      }
    }
  }
  function navigate(p) {
    if (p === 1 && c && !c.customer) return;
    if (p === 1 && c) setClient(c.customer);
    if (p === 2 && c?.provider) setPro(c.provider);
    toggle(false);
    warn("");
    go(p);
  }
  async function mutate(action, details = {}, who = "admin", i = c?.id) {
    if (busy) return;
    spin(true);
    warn("");
    try {
      const r =
        action === "reset"
          ? await api("reset", { confirm: "reset demo" })
          : await api(
              "action",
              { action, event: crypto.randomUUID(), id: i, ...details },
              who,
            );
      if (action === "reset") {
        go(0);
        select("GS-1024");
        filterBy("All");
        search("");
      }
      if (action === "create" || (action === "report" && r.id)) {
        setClient(who);
        filterBy("All");
        search("");
        pick(r.id);
        go(1);
      }
      show("");
      await load();
    } catch (e) {
      warn(e.message);
    } finally {
      spin(false);
    }
  }
  const actions = {
    mutate,
    busy,
    show,
    select,
    navigate,
    data,
    c,
    people,
    demo,
  };
  if (login || !data)
    return (
      <main className="login">
        <img width="54" src="/mark.svg" />
        <h1>GharSathi</h1>
        {login ? (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              warn("");
              auth(e.target.keyinput.value);
            }}
          >
            <label>
              Dashboard access token
              <input name="keyinput" type="password" required />
            </label>
            <button className="primary">Sign in</button>
          </form>
        ) : (
          <p>Connecting to service desk…</p>
        )}
        {error}
      </main>
    );
  const groups = [
    ["All", rows, Layers3],
    [
      "Active",
      rows.filter(
        (x) => !x.paused && x.status !== "Resolved" && x.status !== "Cancelled",
      ),
      Clock3,
    ],
    ["Escalated", rows.filter((x) => x.paused), Headset],
    ["Resolved", rows.filter((x) => x.status === "Resolved"), CircleCheck],
  ];
  const visible = groups
    .find((g) => g[0] === filter)[1]
    .filter((x) =>
      [x.name, x.issue, x.id, x.trade, x.status]
        .join(" ")
        .toLowerCase()
        .includes(q.toLowerCase()),
    );
  const current = visible.find((x) => x.id === id) || visible[0];
  const selected =
    rows.find((x) => x.customer === client && x.id === id) ||
    rows.find((x) => x.customer === client);
  return (
    <div className="shell" inert={busy} aria-busy={busy}>
      <aside className={mobile ? "expanded" : ""}>
        <div className="brand">
          <img src="/mark.svg" />
          GharSathi
        </div>
        <div className="menuLabel">Workspace</div>
        {nav.map(
          ([t, I], k) =>
            (demo ||
              (admin && (k === 0 || k === 3)) ||
              (!admin && k === 2)) && (
              <button
                key={k}
                className={"nav " + (page === k ? "here" : "")}
                onClick={() => navigate(k)}
              >
                <I />
                {t}
                {k === 0 && groups[2][1].length > 0 && (
                  <em aria-hidden="true">{groups[2][1].length}</em>
                )}
              </button>
            ),
        )}
        <div className="grow"></div>
        <div className="note">
          <Radio />
          <b>{demo ? "Demo mode" : "Live mode"}</b>
          <p>
            {demo
              ? "Sample contacts and simulated WhatsApp messages."
              : "Kipps integration enabled"}
          </p>
          {demo && (
            <button onClick={() => show("Reset demo")}>
              <RotateCcw />
              Reset demo
            </button>
          )}
        </div>
        <div className="identity">
          <span className="avatar">GS</span>
          <div>
            <b>{admin ? "Support team" : "Professional"}</b>
            <small>{demo ? "Local workspace" : "GharSathi"}</small>
          </div>
        </div>
      </aside>
      <main>
        <header>
          <button
            aria-label="Menu"
            className="mobile"
            onClick={() => toggle(!mobile)}
          >
            <PanelLeft />
          </button>
          <div className="crumb">
            Workspace <ChevronRight />
          </div>
          <strong>{nav[page][0]}</strong>
          <div className="grow" />
          <span className="connected">
            <i />
            {demo ? "Local demo" : "Connected"}
          </span>
          <button title="Refresh" aria-label="Refresh" onClick={load}>
            <RefreshCw />
          </button>
        </header>
        <div className="content">
          <div className="heading">
            <div>
              <h1>{nav[page][0]}</h1>
              <p>
                {
                  [
                    "Manage visits, guarantees and customer follow-ups.",
                    "WhatsApp simulation · No external messages are sent.",
                    "Accept offers and manage your service visits.",
                    "Review booking decisions and scheduled work.",
                    "WhatsApp simulation · Start with a message in any of five language styles.",
                  ][page]
                }
              </p>
            </div>
            {demo && page < 2 && (
              <div className="buttons starts">
                <button className="outline" onClick={() => navigate(4)}>
                  <MessageCircle />
                  Report a problem
                </button>
                <button className="primary" onClick={() => show("New request")}>
                  <Plus />
                  New request
                </button>
              </div>
            )}
          </div>
          {page === 0 && (
            <>
              <div className="stats">
                {groups.map(([title, list, I], k) => (
                  <button
                    key={title}
                    className={
                      "stat s" + k + (filter === title ? " chosen" : "")
                    }
                    onClick={() => {
                      filterBy(title);
                      search("");
                      if (list.length) select(list[0].id);
                    }}
                  >
                    <span>
                      <I />
                    </span>
                    <div>
                      <small>{k === 0 ? "All requests" : title}</small>
                      <strong>{list.length}</strong>
                    </div>
                  </button>
                ))}
              </div>
              <div className="desk">
                <section className="queue card">
                  <div className="queuehead">
                    <h2>
                      Requests <em>{visible.length}</em>
                    </h2>
                    <label className="search">
                      <Search />
                      <input
                        value={q}
                        onChange={(e) => search(text(e))}
                        placeholder="Search requests"
                        aria-label="Search requests"
                      />
                    </label>
                  </div>
                  <div className="list">
                    {visible.map((x) => (
                      <button
                        key={x.id}
                        className={"request " + (x === current ? "picked" : "")}
                        onClick={() => select(x.id)}
                      >
                        {avatar(x)}
                        <div className="grow">
                          <div className="between">
                            <b>{x.name}</b>
                            <small>{x.id}</small>
                          </div>
                          <p>{x.issue}</p>
                          <div className="between">
                            {badge(x)}
                            <small>{x.language}</small>
                          </div>
                        </div>
                      </button>
                    ))}
                    {visible.length === 0 && (
                      <p className="empty">No matching requests</p>
                    )}
                  </div>
                </section>
                {current ? (
                  <Case
                    key={current.id}
                    {...actions}
                    c={current}
                    open={() => {
                      select(current.id);
                      go(1);
                    }}
                  />
                ) : (
                  <section className="card empty">
                    Choose a different filter to see requests.
                  </section>
                )}
              </div>
            </>
          )}
          {page === 4 && demo && (
            <Returning
              key={client}
              {...actions}
              client={client}
              change={setClient}
            />
          )}
          {page === 1 && (
            <Chat
              key={selected?.id}
              {...actions}
              c={selected}
              client={client}
              choose={(id) => {
                select(id);
              }}
            />
          )}
          {page === 2 && (
            <Provider {...actions} pro={admin ? pro : actor} choose={setPro} />
          )}
          {page === 3 && <HistoryView data={data} />}
        </div>
      </main>
      {modal && (
        <div className="overlay">
          <section role="dialog" aria-label={modal} className="card modal">
            <div className="between">
              <h2>{modal}</h2>
              <button aria-label="Close" onClick={() => show("")}>
                <X />
              </button>
            </div>
            {modal === "Reset demo" ? (
              <>
                <p>
                  This replaces all local sample requests and tickets with the
                  original examples.
                </p>
                <button className="primary" onClick={() => mutate("reset")}>
                  Restore samples
                </button>
              </>
            ) : (
              <New {...actions} client={client} change={setClient} />
            )}
          </section>
        </div>
      )}
      {error && (
        <button role="alert" className="toast" onClick={() => warn("")}>
          {error}
          <X />
        </button>
      )}
    </div>
  );
}
function Case({ c, data, demo, open, mutate }) {
  const [tab, choose] = useState("Activity"),
    [msg, draft] = useState("");
  const elapsed = c.completed
    ? Math.max(0, (c.reported || data.clock) - c.completed) / 3600
    : 0;
  const good = elapsed <= c.hours && !c.used;
  const reason = c.used
    ? "Free return visit used"
    : good
      ? "Within guarantee"
      : "Guarantee expired";
  return (
    <section className="card detail">
      <div className="between">
        <span className="ref">
          {c.id} · {c.trade}
        </span>
        {badge(c)}
      </div>
      <h2>{c.issue}</h2>
      <div className="customer">
        {trade(c)}
        <div className="grow">
          <b>{c.name}</b>
          <small>
            {c.language} · PIN {c.pin}
          </small>
        </div>
        {demo && (
          <button className="outline" onClick={open}>
            <MessageCircle />
            Open chat
          </button>
        )}
      </div>
      {c.completed ? (
        <div className={"policy " + (good ? "" : "expired")}>
          <div className="between">
            <strong>
              <ShieldCheck />
              {reason}
            </strong>
            <b>
              {Math.floor(elapsed)}h / {c.hours}h
            </b>
          </div>
          <div className="track">
            <div
              style={{ width: Math.min(100, (elapsed / c.hours) * 100) + "%" }}
            />
          </div>
          <div className="between">
            <small>
              {c.reported ? "At time of report" : "Since original visit"}
            </small>
            <small>
              {c.used
                ? "1 of 1 revisits used"
                : good
                  ? Math.ceil(c.hours - elapsed) + "h remaining"
                  : "Outside coverage"}
            </small>
          </div>
        </div>
      ) : (
        <p className="waiting">
          {c.trade === "Support"
            ? "Support request · No repair selected"
            : "Coverage starts after the original visit."}
        </p>
      )}
      {data.jobs.some(
        (j) =>
          j.case_id === c.id &&
          j.kind === "offer" &&
          j.ref === c.id + "-" + c.offer + "-offer" &&
          ["review", "submitted"].includes(j.state),
      ) &&
        c.status === "Pending" && (
          <div className="handoff">
            <b>Verify offer delivery</b>
            <p>No confirmed receipt. Response timer paused.</p>
          </div>
        )}
      {c.paused && (
        <div className="handoff">
          <b>{c.reason}</b>
          <small>{c.ticket} · Automation paused</small>
          <input
            value={msg}
            placeholder={
              demo
                ? "Write a reply or resolution"
                : "Record outcome after Inbox release"
            }
            onChange={(e) => draft(text(e))}
          />
          <div className="buttons">
            <button
              className="outline"
              onClick={() => {
                mutate(demo ? "reply" : "assign", { text: msg }, "admin", c.id);
                draft("");
              }}
              disabled={demo && !msg}
            >
              {demo ? "Send demo reply" : "Mark assigned"}
            </button>
            <button
              className="primary"
              disabled={!msg}
              onClick={() =>
                mutate("resolve", { text: msg, released: true }, "admin", c.id)
              }
            >
              {demo ? "Resolve ticket" : "Inbox released · Resolve"}
            </button>
          </div>
        </div>
      )}
      <div className="tabs">
        {["Activity", "Booking details", "Messages"].map((t) => (
          <button
            key={t}
            className={t === tab ? "tab" : ""}
            onClick={() => choose(t)}
          >
            {t}
          </button>
        ))}
      </div>
      {tab === "Activity" ? (
        <Timeline events={c.events} />
      ) : tab === "Booking details" ? (
        <dl>
          {Object.entries({
            Professional: c.professional || "Unassigned",
            "Visit time": c.at ? fmt(c.at) + " IST" : "Unassigned",
            "Visit charge": c.fee != null ? "₹" + c.fee : "Awaiting quote",
            "Offer attempts": c.tried.length,
            "Free revisit": c.used ? "Used" : c.revisit ? "Approved" : "Unused",
            "Customer rating": c.rating || "Pending",
          }).map(([k, v]) => (
            <div key={k} className="between">
              <dt>{k}</dt>
              <dd>{v}</dd>
            </div>
          ))}
        </dl>
      ) : (
        <Messages c={c} />
      )}
    </section>
  );
}
function Timeline({ events }) {
  return (
    <div className="timeline">
      {events.map((e, k) => (
        <div key={k} className="entry">
          <span>
            <Check />
          </span>
          <div className="grow">
            <div className="between">
              <b>{e.title}</b>
              <small>{fmt(e.stamp)}</small>
            </div>
            <p>{e.detail}</p>
          </div>
        </div>
      ))}
    </div>
  );
}
function Messages({ c }) {
  const ref = useRef();
  useEffect(() => {
    ref.current.scrollTop = ref.current.scrollHeight;
  }, [c.messages.length]);
  return (
    <div ref={ref} className="messages">
      {c.messages.map((m, k) => (
        <div key={k} className={"bubble " + m.side}>
          <small>
            {m.side === "agent"
              ? "GharSathi"
              : m.side === "operator"
                ? "Support"
                : c.name}
          </small>
          {m.text}
        </div>
      ))}
    </div>
  );
}
function Returning({ data, people, client, change, mutate, busy }) {
  const [value, draft] = useState("");
  const person = people.find((x) => x.id === client);
  const thread = data.questions[client];
  const history = data.cases.filter((c) => c.customer === client);
  const send = (t, choice) => {
    if (t.trim()) {
      mutate("report", { text: t, choice }, client, null);
      draft("");
    }
  };
  return (
    <div className="split">
      <section className="card conversation">
        <div className="between">
          {avatar(person)}
          <select
            aria-label="Returning contact"
            value={client}
            onChange={(e) => change(text(e))}
          >
            {people
              .filter((p) => p.role === "customer")
              .map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
          </select>
          <span className="grow" />
          <span className="badge green">{person.language}</span>
        </div>
        {thread ? (
          <Messages c={{ ...person, messages: thread.messages }} />
        ) : (
          <div className="welcome">
            <span>
              <MessagesSquare />
            </span>
            <h2>What went wrong?</h2>
            <p>
              Describe the issue in your own words. You can switch languages as
              you go.
            </p>
          </div>
        )}
        <div className="buttons samples">
          {thread
            ? thread.choices.map((item) => (
                <button
                  className="outline"
                  key={item.id}
                  onClick={() => send(item.label, item.id)}
                >
                  {item.label} · {item.issue}
                </button>
              ))
            : [
                "আবার একই সমস্যা হচ্ছে",
                "Fan ta abar cholchhe na",
                "Kitchen tap is fine, bathroom tap leaking",
              ].map((t) => (
                <button className="outline" key={t} onClick={() => send(t)}>
                  {t}
                </button>
              ))}
          {thread && (
            <button className="outline" onClick={() => send("I need a human")}>
              Talk to a person
            </button>
          )}
        </div>
        <form
          className="compose"
          onSubmit={(e) => {
            e.preventDefault();
            send(value);
          }}
        >
          <input
            maxLength={600}
            aria-label="Report message"
            value={value}
            onChange={(e) => draft(text(e))}
            placeholder={
              thread ? "Reply in any language style…" : "Type as the customer…"
            }
          />
          <button
            className="primary"
            aria-label="Send report"
            disabled={busy || !value.trim()}
          >
            <Send />
          </button>
        </form>
      </section>
      <section className="card side memory">
        <div className="between">
          <h2>Contact history</h2>
          <span className="badge blue">Sample data</span>
        </div>
        <p>
          {person.name} · {person.language} · {history.length} requests
        </p>
        {thread && (
          <div className="decision">
            <b>Waiting for clarification</b>
            <small>Report received {fmt(thread.reported)} IST</small>
            <p>Original report time saved. No visit requested.</p>
          </div>
        )}
        {history.map((c) => (
          <div className="job" key={c.id}>
            {trade(c)}
            <div className="grow">
              <small>
                {c.id} · {c.trade} {c.pin}
              </small>
              <b>{c.issue}</b>
              {c.completed ? (
                <p>
                  {Math.floor((data.clock - c.completed) / 3600)}h since visit ·{" "}
                  {c.hours}h guarantee
                </p>
              ) : (
                <p>{c.status}</p>
              )}
            </div>
          </div>
        ))}
        <small>
          Only this contact’s repairs are considered. A new visit requires
          approval.
        </small>
      </section>
    </div>
  );
}

function Decision({ c, data }) {
  const offer = data.jobs.find(
    (j) => j.ref === c.id + "-" + c.offer + "-offer",
  );
  const approval = c.events?.find((e) => e.title === "Customer approved offer");
  return (
    <div className="decision">
      <b>
        <ShieldCheck />
        {c.paused
          ? c.priority + " · " + c.reason
          : c.decision || "Visit status"}
      </b>
      {c.completed && (
        <p>
          {Math.floor(((c.reported || data.clock) - c.completed) / 3600)}h{" "}
          {c.reported ? "at report" : "since visit"} · {c.hours}h guarantee ·{" "}
          {c.used
            ? "Revisit used"
            : c.status === "Review coverage"
              ? "Expired"
              : "1 revisit limit"}
        </p>
      )}
      {c.paused ? (
        <p>{c.ticket} · Automation paused</p>
      ) : c.status === "Cancelled" ? (
        <p>Cancelled · No active visit</p>
      ) : c.status === "Covered" ||
        c.status === "Choose provider" ||
        c.status === "Choose replacement" ? (
        <p>Awaiting customer approval</p>
      ) : (
        approval && <p>Approved · {approval.detail}</p>
      )}
      {offer && (
        <small>
          Offer · {offer.state} {offer.note}
        </small>
      )}
    </div>
  );
}
function Chat({ c, data, mutate, choose, navigate, busy }) {
  const [value, draft] = useState("");
  if (!c) return <p>Select a request in Support desk.</p>;
  const act = (kind, details) => mutate(kind, details, c.customer, c.id);
  const returnTime = future();
  const say = (t) => {
    act("message", { text: t });
    draft("");
  };
  const choices =
    {
      "Check outcome": c.used
        ? ["Thik hoyeche", "Still not working"]
        : c.trade === "Plumbing"
          ? ["Abar jol porchhe", "It works now"]
          : ["I dispute this charge", "Still not working", "It works now"],
      "Review coverage": ["I dispute this charge"],
    }[c.status] || [];
  return (
    <div className="split">
      <section className="card conversation">
        <div className="between">
          {avatar(c)}
          <select
            aria-label="Conversation"
            value={c.id}
            onChange={(e) => choose(text(e))}
          >
            {data.cases.map((v) => (
              <option key={v.id} value={v.id}>
                {v.name} · {v.id}
              </option>
            ))}
          </select>
          <span className="grow"></span>
          {badge(c)}
        </div>
        <Messages c={c} />
        <div className="buttons">
          {choices.map((t) => (
            <button className="outline" key={t} onClick={() => say(t)}>
              {t}
            </button>
          ))}
          {c.status === "Covered" && (
            <button
              className="primary"
              onClick={() => act("revisit", { at: returnTime })}
            >
              Book free revisit
            </button>
          )}
          {c.status === "Awaiting feedback" &&
            [1, 2, 3, 4, 5].map((n) => (
              <button
                key={n}
                className="outline"
                onClick={() => act("rate", { rating: n })}
              >
                {n} stars
              </button>
            ))}
        </div>
        <form
          className="compose"
          onSubmit={(e) => {
            e.preventDefault();
            if (value.trim()) say(value);
          }}
        >
          <input
            aria-label="Customer message"
            value={value}
            onChange={(e) => draft(text(e))}
            placeholder="Type as the customer…"
          />
          <button className="primary" aria-label="Send message" disabled={busy}>
            <Send />
          </button>
        </form>
      </section>
      <section className="card side">
        <span className="ref">
          {c.trade}
          {c.pin && " · " + c.pin}
        </span>
        <h2>{c.issue}</h2>
        <p>
          {c.id} · {c.at && fmt(c.at) + " IST · "}
          {c.language}
        </p>
        {(c.decision || c.paused || c.reported || c.quoted) && (
          <Decision c={c} data={data} />
        )}
        {c.professional && (
          <p>
            <b>
              {c.completed && !c.revisit && "Original visit · "}
              {c.professional} · ₹{c.fee}
            </b>
          </p>
        )}
        {c.status === "Covered" && (
          <p>
            ₹0 return visit with {c.professional} at {fmt(returnTime)} IST,
            subject to acceptance.
          </p>
        )}
        {["Choose provider", "Choose replacement"].includes(c.status) &&
          c.options.map((p) => (
            <button
              className="option"
              key={p.id}
              onClick={() =>
                act("choose", { provider: p.id, fee: p.fee, at: c.at })
              }
            >
              <b>
                {p.name} · ★ {p.rating}
              </b>
              Approve ₹{p.fee}
              <ChevronRight />
            </button>
          ))}
        {[
          "Reschedule",
          "Choose replacement",
          "Choose provider",
          "Confirmed",
        ].includes(c.status) && (
          <div className="buttons">
            {[4, 24].map((n) => (
              <button
                className="outline"
                key={n}
                onClick={() => act("reschedule", { at: future(n) })}
              >
                Try {fmt(future(n))}
              </button>
            ))}
          </div>
        )}
        {[
          "Confirmed",
          "Pending",
          "Choose replacement",
          "Reschedule",
          "Choose provider",
        ].includes(c.status) && (
          <button className="outline" onClick={() => act("cancel")}>
            {c.quoted && c.status === "Choose provider"
              ? "Decline quote"
              : "Cancel visit"}
          </button>
        )}
        {c.paused ? (
          <p>Automation paused · Support requested</p>
        ) : (
          <button className="outline" onClick={() => act("human")}>
            Talk to a person
          </button>
        )}
        <button
          className="primary"
          onClick={() => navigate(c.paused || !c.provider ? 0 : 2)}
        >
          {c.paused
            ? "View support ticket"
            : !c.provider
              ? "View request"
              : "View provider jobs"}
          <ArrowUpRight />
        </button>
      </section>
    </div>
  );
}
function Provider({ demo, people, data, pro, choose, mutate, select }) {
  const rows = data.cases.filter((x) => x.provider === pro);
  return (
    <section className="card side">
      <div className="between">
        <h2>Assigned visits</h2>
        {demo && (
          <select
            aria-label="Professional"
            value={pro}
            onChange={(e) => choose(text(e))}
          >
            {people
              .filter((p) => p.role === "provider")
              .map((p) => (
                <option value={p.id} key={p.id}>
                  {p.name}
                </option>
              ))}
          </select>
        )}
      </div>
      {rows.map((x) => (
        <div className="job" key={x.id}>
          {trade(x)}
          <div className="grow">
            <small>
              {x.id} · {x.name} · {x.pin}
            </small>
            <b>
              {x.issue} · ₹{x.fee}
              {x.revisit ? " · Return visit" : ""}
            </b>
            <p>{fmt(x.at)} IST</p>
          </div>
          {badge(x)}
          <div className="buttons">
            {(
              {
                Pending: ["Accept", "Decline"],
                Confirmed: ["Start visit"],
                "In progress": ["Complete visit"],
              }[x.status] || []
            ).map((t) => (
              <button
                className={t === "Decline" ? "outline" : "primary"}
                key={t}
                onClick={() => {
                  select(x.id);
                  mutate(
                    t.split(" ")[0].toLowerCase(),
                    { offer: x.offer },
                    pro,
                    x.id,
                  );
                }}
              >
                {t}
              </button>
            ))}
          </div>
        </div>
      ))}
      {!rows.length && <p>No assigned visits.</p>}
    </section>
  );
}
function HistoryView({ data }) {
  return (
    <div className="split">
      <section className="card side">
        <h2>Decision history</h2>
        <Timeline
          events={data.cases
            .flatMap((c) =>
              c.events.map((e) => ({ ...e, title: c.id + " · " + e.title })),
            )
            .sort((a, b) => b.stamp - a.stamp)}
        />
      </section>
      <section className="card side">
        <h2>Worker jobs</h2>
        {data.jobs.length === 0 && (
          <p>Jobs appear when you change a request.</p>
        )}
        {data.jobs.map((j) => (
          <div className="job" key={j.id}>
            <div>
              <b>
                {j.kind} · {j.case_id}
              </b>
              <small>
                {fmt(j.due)} · {j.kind !== "cancellation" && j.note}
              </small>
              {j.message_ref && <small>Message reference saved</small>}
            </div>
            <span
              className={"badge " + (j.state === "review" ? "red" : "blue")}
            >
              {j.state}
            </span>
          </div>
        ))}
      </section>
    </div>
  );
}
function New({ client, change, people, mutate, busy }) {
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        let form = Object.fromEntries(new FormData(e.target));
        form.at = Date.parse(form.at + ":00+05:30") / 1000;
        mutate("create", form, client);
      }}
    >
      <label>
        Customer
        <select value={client} onChange={(e) => change(text(e))}>
          {people
            .filter((p) => p.role === "customer")
            .map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
        </select>
      </label>
      <label>
        Service
        <select name="trade">
          <option>Plumbing</option>
          <option>Electrical</option>
        </select>
      </label>
      <label>
        Problem
        <input name="issue" placeholder="What needs fixing?" required />
      </label>
      <label>
        PIN code
        <input
          name="pin"
          pattern="[1-9][0-9]{5}"
          defaultValue="721636"
          required
        />
      </label>
      <label>
        Visit time · IST
        <input
          type="datetime-local"
          required
          name="at"
          defaultValue={timeInput()}
        />
      </label>
      <label>
        Language
        <select
          name="language"
          key={client}
          defaultValue={people.find((p) => p.id === client)?.language}
        >
          {languages.map((l) => (
            <option key={l}>{l}</option>
          ))}
        </select>
      </label>
      <button className="primary" disabled={busy}>
        Find professionals
      </button>
    </form>
  );
}
createRoot(document.getElementById("root")).render(<App />);
