import React, { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  Settings2,
  ChevronDown,
  Plus,
  House,
  CirclePlus,
  Users,
  Layers,
  CalendarDays,
  AudioLines,
  Clock3,
  ChevronRight,
  FolderOpen,
  Download,
  Upload,
  Check,
  Clapperboard,
  Camera,
  X,
  FileText,
  ShieldCheck,
  OctagonX,
  Play,
  SunMoon,
  Film,
  LockKeyhole,
} from "lucide-react";
import "./style.css";

type Space = { id: string; name: string; studio: "cinematic" | "influencer" };
type Asset = {
  id: string;
  name: string;
  kind: string;
  bytes: number;
  review: string;
};
type Payload = {
  look: string;
  title: string;
  width: number;
  offset: number;
  assets: string[];
  proof: string | null;
};
type Job = {
  id: string;
  workflow: string;
  status: string;
  due: number;
  runtime: number;
  actual: number | null;
  repeat_days: number;
  error: string;
  result: string;
  payload: Payload;
  completed?: number;
};
type State = {
  current: Space;
  spaces: Space[];
  assets: Asset[];
  jobs: Job[];
  workflows: Record<string, boolean>;
  revision: string;
  rights: { kind: string; evidence: string }[];
  halted: boolean;
  budget: {
    available: number;
    studio_limit: number;
    ceiling: number;
    reserve: number;
  };
  events: { message: string; created: number }[];
};
const nav = ["Home", "Create", "Talent", "Library", "Schedule"];
const tabs = [House, CirclePlus, Users, Layers, CalendarDays];
const names: Record<string, string> = {
  frame: "Single frame",
  motion: "Motion proof",
  contact: "Contact sheet",
  dataset: "Dataset package",
};
const dollars = (n: number) => "$" + (n / 1e6).toFixed(2);
const time = (t: number) =>
  new Date(t * 1000).toLocaleString("en-US", {
    timeZone: "America/Chicago",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
const pretty = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
const imageKinds = [
  "pose",
  "wardrobe",
  "reference",
  "environment",
  "image",
  "sheet",
];
async function api(path: string, body?: unknown, key?: string) {
  const r = await fetch("/api/" + path, {
    method: body === undefined ? "GET" : "POST",
    headers: {
      "x-dns-request": "1",
      ...(body instanceof FormData
        ? {}
        : { "content-type": "application/json" }),
      ...(key ? { "idempotency-key": key } : {}),
    },
    body: body instanceof FormData ? body : JSON.stringify(body),
  });
  if (r.status === 401) throw Error("Sign in required");
  const v = await r.json();
  if (!r.ok)
    throw Error(
      typeof v.detail === "string"
        ? v.detail
        : v.detail?.[0]?.msg || "Check the selected inputs",
    );
  return v;
}
function App() {
  const [s, setS] = useState(localStorage.space || "dns"),
    [page, go] = useState("Home"),
    [data, set] = useState<State>(),
    [error, err] = useState(""),
    [busy, lock] = useState(false);
  const [theme, mode] = useState(localStorage.mode || "dark"),
    [switching, menu] = useState(false),
    [open, view] = useState(""),
    [flow, choose] = useState(""),
    [title, write] = useState(""),
    [look, style] = useState("amber"),
    [width, size] = useState(640),
    [ids, select] = useState<string[]>([]),
    [proof, match] = useState(""),
    [offset, seek] = useState(0),
    [when, schedule] = useState(""),
    [days, repeat] = useState(0),
    [limit, cap] = useState(300),
    [kind, category] = useState("reference"),
    [filter, show] = useState("all"),
    [cues, track] = useState<{ start: number; word: string }[]>([]);
  const input = useRef<HTMLInputElement>(null);
  const generation = useRef(0);
  const [calendar, day] = useState("");
  const [notice, notify] = useState("");
  const completed = useRef(new Set<string>());
  useEffect(() => {
    if (!data) return;
    const latest = data.jobs.filter((j) =>
      ["done", "failed"].includes(j.status),
    );
    if (completed.current.has("ready")) {
      const fresh = latest.find((j) => !completed.current.has(j.id));
      if (fresh) notify(names[fresh.workflow] + " · " + pretty(fresh.status));
    }
    completed.current = new Set(["ready", ...latest.map((j) => j.id)]);
  }, [data]);
  useEffect(() => {
    const id = setTimeout(() => notify(""), 5000);
    return () => clearTimeout(id);
  }, [notice]);
  const byDate = (j: Job) =>
    !calendar ||
    new Intl.DateTimeFormat("sv-SE", { timeZone: "America/Chicago" }).format(
      new Date(j.due * 1000),
    ) === calendar;
  const refresh = async () => {
    const n = ++generation.current;
    const d = await api(s + "/state");
    if (n === generation.current) {
      set(d);
      if (error === "Sign in required") err("");
    }
  };
  useEffect(() => {
    const load = () => refresh().catch((e) => err(e.message));
    load();
    let t = setInterval(load, 4000);
    return () => {
      generation.current++;
      clearInterval(t);
    };
  }, [s]);
  useEffect(() => {
    localStorage.mode = theme;
    document.documentElement.dataset.theme = theme;
  }, [theme]);
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [page]);
  async function perform(fn: () => Promise<unknown>, then?: () => void) {
    if (busy) return;
    lock(true);
    err("");
    try {
      await fn();
      await refresh();
      then?.();
    } catch (e) {
      err((e as Error).message);
    } finally {
      lock(false);
    }
  }
  const post = (p: string, b: unknown = {}, then?: () => void) =>
    perform(() => api(s + "/" + p, b), then);
  const change = (v: Space, to = page) => {
    generation.current++;
    localStorage.space = v.id;
    day("");
    notify("");
    completed.current.clear();
    setS(v.id);
    if (v.id !== s) set(undefined);
    go(to);
    choose("");
    menu(false);
    view("");
    select([]);
    match("");
    track([]);
    seek(0);
    write("");
    schedule("");
    repeat(0);
    show("all");
    category("reference");
    style(v.studio === "cinematic" ? "amber" : "natural");
    err("");
  };
  if (error === "Sign in required")
    return (
      <main>
        <h1>Studio OS</h1>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const password = new FormData(e.currentTarget).get("key");
            perform(() => api("session", { password }));
          }}
        >
          <label>
            Private owner key
            <input required type="password" name="key" />
          </label>
          <button className="primary">Sign in</button>
        </form>
      </main>
    );
  if (!data || data.current.id !== s)
    return (
      <main>
        <h1>Studio OS</h1>
        {error || "Connecting…"}
        {error && (
          <button
            onClick={() => {
              localStorage.removeItem("space");
              location.reload();
            }}
          >
            Reconnect to DNS
          </button>
        )}
      </main>
    );
  const d = data,
    cin = d.current.studio === "cinematic",
    studio = cin ? "Cinematic Studio" : "Influencer Studio";
  const active = d.jobs.filter((j) => j.status === "running"),
    queued = d.jobs.filter((j) => j.status === "queued");
  const file = (a: Asset) => "/api/" + s + "/assets/" + a.id;
  const current = d.assets.find((a) => a.id === open);
  const available = d.assets.filter((a) =>
    cin ? a.kind === "timing" : imageKinds.slice(0, 4).includes(a.kind),
  );
  const upload = async (files: File[]) => {
    const next: string[] = [];
    for (const f of files) {
      const b = new FormData();
      b.set("file", f);
      const a = await api(s + "/upload?kind=" + (cin ? "timing" : kind), b);
      next.push(a.id);
    }
    if (!cin) select([...new Set([...ids, ...next])].slice(0, 32));
  };
  const importer = (
    <>
      <input
        ref={input}
        type="file"
        hidden
        multiple={!cin}
        accept={cin ? ".csv" : "image/jpeg,image/png,image/webp"}
        onChange={(e) => {
          const files = Array.from(e.target.files || []);
          e.target.value = "";
          perform(() => upload(files));
        }}
      />
    </>
  );
  const library = (items: Asset[], pick = false) => (
    <div className="gallery">
      {items.map((a) => (
        <button
          className={"tile " + (pick && ids.includes(a.id) ? "selected" : "")}
          key={a.id}
          onClick={() =>
            pick
              ? select(
                  ids.includes(a.id)
                    ? ids.filter((x) => x !== a.id)
                    : [...ids, a.id].slice(0, 32),
                )
              : view(a.id)
          }
        >
          {imageKinds.includes(a.kind) ? (
            <img loading="lazy" src={file(a) + "?view=true"} />
          ) : (
            <span className="document">
              {a.kind === "video" ? <Film /> : <FileText />}
              {pretty(a.kind)}
            </span>
          )}
          <strong>{a.name}</strong>
          {!pick && (
            <small>
              {a.review === "pending"
                ? Math.ceil(a.bytes / 1024) + " KB"
                : pretty(a.review)}
            </small>
          )}
        </button>
      ))}
    </div>
  );
  const jobs = (list: Job[]) => (
    <div className="panel">
      {list.map((j) => (
        <div className="run" key={j.id}>
          <div>
            <b>{names[j.workflow]}</b>
            <small>
              {time(j.due)}
              {j.repeat_days ? " · Every " + j.repeat_days + "d" : ""}
            </small>
            <small>
              {pretty(j.status)} · $0.00{" "}
              {j.actual === null ? "estimate" : "local"}{" "}
              {j.completed ? " · " + j.completed + " processed" : ""}
            </small>
            {j.error && <small>{j.error}</small>}
          </div>
          {["queued", "running"].includes(j.status) && (
            <button
              className="link danger"
              onClick={() => post("cancel/" + j.id)}
            >
              Cancel
            </button>
          )}
          {j.result && (
            <button className="link" onClick={() => view(j.result)}>
              Review
            </button>
          )}
        </div>
      ))}
    </div>
  );
  const row = (icon: React.ReactNode, text: string, action: () => void) => (
    <button className="row" onClick={action}>
      {icon}
      <span>{text}</span>
      <ChevronRight size={18} />
    </button>
  );
  const approve = (key: string) =>
    post(
      "approval/" +
        key +
        "?version=" +
        d.revision +
        "&enable=" +
        !d.workflows[key],
    );
  const launch = () =>
    perform(
      () =>
        api(
          s + "/jobs",
          {
            workflow: flow,
            runtime: limit,
            when: when || null,
            repeat_days: days,
            payload: {
              title,
              look,
              width,
              assets: ids,
              offset,
              proof: proof || null,
            },
          },
          crypto.randomUUID(),
        ),
      () => {
        schedule("");
        repeat(0);
        day("");
        go("Schedule");
      },
    );
  const stop = () =>
    perform(() => api("control/" + (d.halted ? "resume" : "halt"), {}));
  const spaceSelect = (v: Space, to: string) => (
    <button className="row" key={v.id} onClick={() => change(v, to)}>
      <b className="avatar">{v.name[0]}</b>
      <span>{v.name}</span>
      {s === v.id ? <Check /> : <ChevronRight />}
    </button>
  );
  return (
    <>
      <main>
        {importer}
        <header>
          <button onClick={() => menu(true)}>
            {d.current.name}
            <ChevronDown size={18} />
          </button>
          <button aria-label="Settings" onClick={() => go("Settings")}>
            <Settings2 />
          </button>
        </header>
        {d.halted && (
          <button className="danger" onClick={() => go("Settings")}>
            Emergency stop active
          </button>
        )}
        {notice && !error && (
          <button
            className="toast"
            role="status"
            onClick={() => {
              notify("");
              go("Schedule");
            }}
          >
            {notice}
            <ChevronRight />
          </button>
        )}
        <h1>{page === "Home" ? "Studio OS" : page}</h1>
        {page === "Home" && (
          <>
            <section className="hero">
              <span>Prepaid balance</span>
              <strong>{dollars(d.budget.available)}</strong>
              <small>Paid compute locked</small>
              <button
                className="primary"
                onClick={() => {
                  choose("");
                  go("Create");
                }}
              >
                <Plus />
                New production
              </button>
            </section>
            <h2>Productions</h2>
            <section className="panel">
              {row(
                <AudioLines />,
                active.length ? active.length + " running" : "No jobs running",
                () => go("Schedule"),
              )}
              {row(
                <Clock3 />,
                queued.length ? time(queued[0].due) : "Nothing scheduled",
                () => go("Schedule"),
              )}
            </section>
            <h2>
              Recent assets
              <button className="link" onClick={() => go("Library")}>
                Library <ChevronRight size={16} />
              </button>
            </h2>
            {d.assets.length ? (
              library(d.assets.slice(0, 4))
            ) : (
              <section className="panel empty">
                {row(<FolderOpen />, "Import your first asset", () =>
                  go("Library"),
                )}
              </section>
            )}
          </>
        )}
        {page === "Create" && (
          <>
            {!flow ? (
              <>
                <div className="panel">
                  {row(<Clapperboard />, "Cinematic Studio", () =>
                    change(d.spaces[0], "Create"),
                  )}
                  {row(<Camera />, "Influencer Studio", () => go("Talent"))}
                </div>
                <h2>{studio}</h2>
                <div className="panel">
                  {Object.keys(d.workflows).map((k) => (
                    <React.Fragment key={k}>
                      {row(
                        k === "motion" ? <Play /> : <Layers />,
                        names[k],
                        () => {
                          style(cin ? "amber" : "natural");
                          select([]);
                          match("");
                          choose(k);
                          seek(0);
                          track([]);
                        },
                      )}
                    </React.Fragment>
                  ))}
                </div>
                <p>
                  {cin
                    ? "Local Blender Cycles · Silent 3D title studies"
                    : "Local image preparation · No model training"}
                </p>
              </>
            ) : (
              <>
                <button className="link" onClick={() => choose("")}>
                  ‹ {studio}
                </button>
                <h2>{names[flow]}</h2>
                {flow === "motion" ? (
                  <label>
                    Approved frame
                    <select
                      value={proof}
                      onChange={(e) => {
                        let x = d.jobs.find((j) => j.id === e.target.value);
                        if (!x) {
                          match("");
                          return;
                        }
                        match(x.id);
                        write(x.payload.title);
                        seek(x.payload.offset);
                        style(x.payload.look);
                        size(x.payload.width);
                        select(x.payload.assets);
                      }}
                    >
                      <option value="">Choose a matching frame</option>
                      {d.jobs
                        .filter(
                          (j) =>
                            j.workflow === "frame" &&
                            d.assets.some(
                              (a) =>
                                a.id === j.result && a.review === "approved",
                            ),
                        )
                        .map((j) => (
                          <option value={j.id} key={j.id}>
                            {j.payload.title || "Timing sheet"} ·{" "}
                            {j.payload.look} · {time(j.due)}
                          </option>
                        ))}
                    </select>
                    <small>
                      Review a single frame in Library first. Renders one silent
                      second at 24 fps.
                    </small>
                  </label>
                ) : cin ? (
                  <>
                    <label>
                      Source
                      <select
                        value={ids[0] || ""}
                        onChange={(e) => {
                          const id = e.target.value;
                          select(id ? [id] : []);
                          track([]);
                          seek(0);
                          if (id)
                            perform(async () => {
                              const v = await api(s + "/timing/" + id);
                              track(v);
                              seek(v[0].start);
                            });
                        }}
                      >
                        <option value="">Custom title</option>
                        {available.map((a) => (
                          <option value={a.id} key={a.id}>
                            {a.name}
                          </option>
                        ))}
                      </select>
                    </label>
                    {ids.length ? (
                      <label>
                        Word timing
                        <select
                          value={offset}
                          onChange={(e) => seek(+e.target.value)}
                        >
                          {cues.map((c, i) => (
                            <option key={i} value={c.start}>
                              {c.start.toFixed(2)}s · {c.word}
                            </option>
                          ))}
                        </select>
                      </label>
                    ) : (
                      <label>
                        Title
                        <input
                          placeholder="Enter your title"
                          value={title}
                          maxLength={24}
                          onChange={(e) => write(e.target.value)}
                        />
                      </label>
                    )}
                    <h3>Lighting</h3>
                    <div className="presets">
                      {["amber", "nocturne", "pearl"].map((k) => (
                        <button
                          key={k}
                          className={"tile " + (look === k ? "selected" : "")}
                          onClick={() => style(k)}
                        >
                          <img src={"/" + k + ".png"} />
                          {pretty(k)}
                        </button>
                      ))}
                    </div>
                    <label>
                      Frame size
                      <select
                        value={width}
                        onChange={(e) => size(+e.target.value)}
                      >
                        <option value={640}>640 × 360 · Test</option>
                        <option value={1920}>1920 × 1080</option>
                        <option value={3840}>3840 × 2160</option>
                      </select>
                    </label>
                  </>
                ) : (
                  <>
                    <label>
                      Sheet style
                      <select
                        value={look}
                        onChange={(e) => style(e.target.value)}
                      >
                        {["natural", "studio", "editorial"].map((k) => (
                          <option value={k} key={k}>
                            {pretty(k)}
                          </option>
                        ))}
                      </select>
                    </label>
                    <h3>Images · {ids.length} / 32</h3>
                    {library(available, true)}
                    <button
                      className="link"
                      onClick={() => input.current?.click()}
                    >
                      <Upload />
                      Add references
                    </button>
                    <p>
                      {flow === "dataset"
                        ? "Includes cleaned JPEGs, basic tone and framing captions, quality flags and a contact sheet."
                        : "Creates a contact sheet for visual review."}{" "}
                      Only use authorized images.
                    </p>
                  </>
                )}
                <label>
                  Start in Chicago
                  <input
                    type="datetime-local"
                    value={when}
                    onChange={(e) => schedule(e.target.value)}
                  />
                  <small>Leave blank to run now</small>
                </label>
                <div className="split">
                  <label>
                    Repeat
                    <select
                      value={[0, 1, 7].includes(days) ? days : -1}
                      onChange={(e) =>
                        repeat(+e.target.value === -1 ? 2 : +e.target.value)
                      }
                    >
                      <option value="0">Once</option>
                      <option value="1">Daily</option>
                      <option value="7">Weekly</option>
                      <option value="-1">Custom</option>
                    </select>
                  </label>
                  <label>
                    Time limit
                    <select
                      value={limit}
                      onChange={(e) => cap(+e.target.value)}
                    >
                      {[60, 300, 900, 1800, 3600].map((n) => (
                        <option key={n} value={n}>
                          {n / 60} min
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
                {days !== 0 && (
                  <label>
                    Every {days} days
                    <input
                      type="range"
                      min="1"
                      max="365"
                      value={days}
                      onChange={(e) => repeat(+e.target.value)}
                    />
                  </label>
                )}
                <h3>
                  Local CPU <span>$0.00 estimated</span>
                </h3>
                <p>No provider charges. This host must stay awake.</p>
                {!d.workflows[flow] ? (
                  <button className="primary" onClick={() => approve(flow)}>
                    <ShieldCheck />
                    Approve {names[flow].toLowerCase()} workflow
                  </button>
                ) : (
                  <button
                    className="primary"
                    disabled={
                      busy ||
                      d.halted ||
                      (flow === "motion"
                        ? !proof
                        : cin
                          ? !ids.length && !title.trim()
                          : !ids.length)
                    }
                    onClick={launch}
                  >
                    <Play />
                    {when ? "Schedule production" : "Run now"}
                  </button>
                )}
              </>
            )}
          </>
        )}
        {page === "Talent" && (
          <>
            <div className="panel">
              {d.spaces.slice(1).map((v) => spaceSelect(v, "Talent"))}
            </div>
            <button
              className="link"
              onClick={() => {
                let name = prompt("New profile name");
                if (name) perform(() => api("spaces", { name }));
              }}
            >
              <Plus />
              Add profile
            </button>
            {!cin && (
              <>
                <h2>{d.current.name}</h2>
                <button className="primary" onClick={() => go("Create")}>
                  <Camera />
                  Influencer Studio
                </button>
                <div className="panel">
                  {row(<Layers />, "Reference library", () => go("Library"))}
                </div>
                <h3>Identity & consent</h3>
                <p>{d.rights[0]?.kind || "Unverified"} · Training locked</p>
                {d.rights[0] && <p>{d.rights[0].evidence}</p>}
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    const f = e.currentTarget;
                    const b = Object.fromEntries(new FormData(f));
                    if (
                      confirm(
                        "Record this identity declaration for " +
                          d.current.name +
                          "?",
                      )
                    )
                      post("rights", b, () => f.reset());
                  }}
                >
                  <select required name="kind" defaultValue="">
                    <option value="" disabled>
                      Choose identity status
                    </option>
                    <option value="fictional">Fictional adult</option>
                    <option value="authorized adult">
                      Authorized real adult
                    </option>
                    <option value="revoked">Revoke authorization</option>
                  </select>
                  <input
                    name="evidence"
                    required
                    minLength={4}
                    maxLength={220}
                    placeholder="Rights record or consent reference"
                  />
                  <button className="link">Save declaration</button>
                </form>
              </>
            )}
          </>
        )}
        {page === "Library" && (
          <>
            {!cin && (
              <label>
                Import into
                <select value={kind} onChange={(e) => category(e.target.value)}>
                  {["reference", "wardrobe", "pose", "environment"].map((k) => (
                    <option value={k} key={k}>
                      {pretty(k)}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <button className="primary" onClick={() => input.current?.click()}>
              <Upload />
              {cin ? "Import word timing CSV" : "Import images"}
            </button>
            <p>
              {cin
                ? "DNS format · word, voice_design, word_start_seconds, word_end_seconds"
                : "JPEG, PNG or WebP · 24 MP maximum"}{" "}
              · 32 MiB per file
            </p>
            <select
              aria-label="Filter"
              value={filter}
              onChange={(e) => show(e.target.value)}
            >
              <option value="all">All assets</option>
              {[...new Set(d.assets.map((a) => a.kind))].map((k) => (
                <option key={k} value={k}>
                  {pretty(k)}
                </option>
              ))}
            </select>
            {library(
              d.assets.filter((a) => filter === "all" || a.kind === filter),
            )}
            {!d.assets.length && <p>No assets in {d.current.name}.</p>}
          </>
        )}
        {page === "Schedule" && (
          <>
            <p>America/Chicago · {d.current.name}</p>
            <label>
              Production date
              <input
                type="date"
                value={calendar}
                onChange={(e) => day(e.target.value)}
              />
            </label>
            {calendar && (
              <button className="link" onClick={() => day("")}>
                Show all dates
              </button>
            )}
            <h2>In progress</h2>
            {jobs(active)}
            {!active.length && <p>No jobs running</p>}
            <h2>Upcoming</h2>
            {jobs(queued.filter(byDate))}
            {!queued.filter(byDate).length && <p>Nothing scheduled</p>}
            <h2>History</h2>
            {jobs(
              d.jobs
                .filter(byDate)
                .filter((j) => !["running", "queued"].includes(j.status)),
            )}
            <button className="link" onClick={() => go("Create")}>
              <Plus />
              Create a production
            </button>
          </>
        )}
        {page === "Settings" && (
          <>
            <section className="panel">
              {row(
                <SunMoon />,
                theme === "dark"
                  ? "Switch to light mode"
                  : "Switch to dark mode",
                () => mode(theme === "dark" ? "light" : "dark"),
              )}
              {row(<Users />, "Manage profiles", () => go("Talent"))}
            </section>
            <h2>Spending</h2>
            <p>
              Lifetime ceiling {dollars(d.budget.ceiling)} · Locked reserve{" "}
              {dollars(d.budget.reserve)}
            </p>
            <p>
              {studio} cap {dollars(d.budget.studio_limit)} · Authorized{" "}
              {dollars(d.budget.available)}
            </p>
            <h2>Connections</h2>
            <p>Owner session · Local CPU</p>
            <p>
              Drive sync, paid providers, GPU workstations and model execution
              are disabled.
            </p>
            <h2>Approved workflows</h2>
            {Object.entries(d.workflows)
              .filter(([, v]) => v)
              .map(([k]) => (
                <button className="row" key={k} onClick={() => approve(k)}>
                  <span>{names[k]}</span>Revoke
                </button>
              ))}
            {!Object.values(d.workflows).some(Boolean) && (
              <p>No approvals in this workspace.</p>
            )}
            <button
              className="stop"
              onClick={() => {
                if (
                  d.halted ||
                  confirm(
                    "Cancel all active and scheduled local jobs across every workspace?",
                  )
                )
                  stop();
              }}
            >
              <OctagonX />
              {d.halted ? "Resume new jobs" : "Emergency stop"}
            </button>
            {
              <button
                className="link"
                onClick={async () => {
                  await fetch("/api/session", {
                    method: "DELETE",
                    headers: { "x-dns-request": "1" },
                  });
                  location.reload();
                }}
              >
                <LockKeyhole />
                Sign out
              </button>
            }
          </>
        )}
      </main>
      <nav>
        {nav.map((v, i) => {
          const Icon = tabs[i];
          return (
            <button
              key={v}
              className={page === v ? "active" : ""}
              onClick={() => {
                go(v);
                choose("");
                err("");
              }}
            >
              <Icon />
              {v}
            </button>
          );
        })}
      </nav>
      {(switching || current) && (
        <div
          className="veil"
          onClick={() => {
            menu(false);
            view("");
          }}
        >
          <section
            role="dialog"
            aria-modal="true"
            onClick={(e) => e.stopPropagation()}
          >
            <button
              className="close"
              aria-label="Close"
              onClick={() => {
                menu(false);
                view("");
              }}
            >
              <X />
            </button>
            {switching ? (
              <>
                <h2>Workspace</h2>
                {d.spaces.map((v) => spaceSelect(v, "Home"))}
              </>
            ) : (
              current && (
                <>
                  <h2>{pretty(current.kind)}</h2>
                  {imageKinds.includes(current.kind) && (
                    <img src={file(current) + "?view=true"} />
                  )}
                  {current.kind === "video" && (
                    <video
                      controls
                      playsInline
                      src={file(current) + "?view=true"}
                    />
                  )}
                  <p>
                    {current.name} · {current.review}
                  </p>
                  <a className="primary" href={file(current)} download>
                    <Download />
                    Download
                  </a>
                  <div className="split">
                    {["approved", "rejected"].map((k) => (
                      <button
                        key={k}
                        className="row"
                        onClick={() =>
                          post(
                            "review/" + current.id + "?status=" + k,
                            {},
                            () => view(""),
                          )
                        }
                      >
                        {k === "approved" ? "Approve" : "Reject"}
                      </button>
                    ))}
                  </div>
                </>
              )
            )}
          </section>
        </div>
      )}
      {error && (
        <button className="toast" onClick={() => err("")}>
          {error} <X />
        </button>
      )}
      {busy && <div className="busy" />}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js");
