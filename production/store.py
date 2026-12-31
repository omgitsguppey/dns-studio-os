import os, sqlite3, hashlib, json, time, uuid, datetime as dt
from pathlib import Path
from contextlib import contextmanager, closing
from zoneinfo import ZoneInfo

ROOT = Path(os.environ.get("DNS_DATA", ".runtime")).resolve()
HERE = Path(__file__).resolve().parent
ZONE = ZoneInfo("America/Chicago")
# Integer millionths of USD. No funding or provider execution endpoint exists.
CEILING, RESERVE, AUTHORIZED = 0, 0, 0
CAPS = {"cinematic": 0, "influencer": 0}
WORKFLOWS = {
    "frame": "cinematic",
    "motion": "cinematic",
    "dataset": "influencer",
    "contact": "influencer",
}


def revision():
    h = hashlib.sha256()
    for path in sorted(HERE.glob("*.py")):
        h.update(path.read_bytes())
    return h.hexdigest()


def now():
    return int(time.time())


def uid():
    return uuid.uuid4().hex


def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False)


def need(condition, msg):
    if not condition:
        raise ValueError(msg)


def initialize():
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(ROOT / "studio.db")) as db:
        db.executescript((HERE / "schema.sql").read_text())


@contextmanager
def transaction(write=True):
    with closing(sqlite3.connect(ROOT / "studio.db", timeout=10)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        with db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db


def row(db, sql, *args):
    x = db.execute(sql, args).fetchone()
    need(x is not None, "Record unavailable in this workspace")
    return dict(x)


def rows(db, sql, *args):
    return [dict(r) for r in db.execute(sql, args)]


def space(db, s):
    return row(db, "SELECT * FROM spaces WHERE id=?", s)


def asset(db, s, a):
    return row(db, "SELECT * FROM assets WHERE space=? AND id=?", s, a)


def event(db, s, msg):
    db.execute(
        "INSERT INTO events(space,message,created) VALUES(?,?,?)", (s, msg, now())
    )


def balance(db, s):
    w = space(db, s)
    q = "SELECT COALESCE(SUM(COALESCE(actual,reserved)),0) AS used FROM ledger JOIN jobs ON jobs.id=ledger.job JOIN spaces ON spaces.id=jobs.space"
    used = row(db, q)["used"]
    group = row(db, q + " WHERE studio=?", w["studio"])["used"]
    local = row(db, q + " WHERE jobs.space=?", s)["used"]
    remaining = min(
        AUTHORIZED - used,
        CEILING - RESERVE - used,
        CAPS[w["studio"]] - group,
        w["cap"] - local,
    )
    return dict(
        authorized=AUTHORIZED,
        available=max(0, remaining),
        allocated=w["cap"],
        studio_limit=CAPS[w["studio"]],
        committed=used,
        workspace_committed=local,
        ceiling=CEILING,
        reserve=RESERVE,
        currency="USD",
        unit="micro",
        paid_enabled=False,
    )


def reserve(db, s, job, amount, limit):
    need(
        type(amount) is int
        and 0 <= amount <= limit
        and amount <= balance(db, s)["available"],
        "Insufficient authorized prepaid funds",
    )
    db.execute("INSERT INTO ledger(job,reserved) VALUES(?,?)", (job, amount))


def wall_time(local):
    # Fold 0 is the first occurrence. Reject missing wall times, never shift silently.
    d = dt.datetime.strptime(local, "%Y-%m-%dT%H:%M")
    ts = int(d.replace(tzinfo=ZONE, fold=0).timestamp())
    need(
        dt.datetime.fromtimestamp(ts, ZONE).replace(tzinfo=None) == d,
        "This Chicago time does not exist",
    )
    return ts


def next_wall(local, days, after):
    d = dt.datetime.strptime(local, "%Y-%m-%dT%H:%M")
    for _ in range(40000):
        d += dt.timedelta(days=days)
        val = d.isoformat(timespec="minutes")
        try:
            ts = wall_time(val)
        except ValueError:
            continue
        if ts > after:
            return val, ts
    raise ValueError("Recurrence out of range")


def approved(db, s, workflow):
    return bool(
        db.execute(
            "SELECT 1 FROM approvals WHERE space=? AND workflow=? AND revision=?",
            (s, workflow, revision()),
        ).fetchone()
    )


def submit(db, s, data, key, parent=None):
    existing = db.execute(
        "SELECT * FROM jobs WHERE space=? AND request_key=?", (s, key)
    ).fetchone()
    if existing:
        return dict(existing)
    need(
        not row(db, "SELECT halted FROM settings")["halted"], "Emergency stop is active"
    )
    w = space(db, s)
    kind = data["workflow"]
    need(
        WORKFLOWS.get(kind) == w["studio"] and approved(db, s, kind),
        "Approve this workflow version in its workspace first",
    )
    need(data["provider"] == "local" and data["limit"] == 0, "Paid compute is locked")
    payload = data["payload"]
    ids = payload["assets"]
    need(len(set(ids)) == len(ids), "Duplicate input")
    inputs = [asset(db, s, i) for i in ids]
    if w["studio"] == "influencer":
        need(
            inputs
            and all(
                i["kind"] in ("reference", "wardrobe", "pose", "environment")
                for i in inputs
            ),
            "Select images in this workspace",
        )
        need(payload["look"] in ("natural", "studio", "editorial"), "Unknown layout")
    else:
        need(payload["look"] in ("amber", "nocturne", "pearl"), "Unknown lighting")
        need(
            len(inputs) <= 1 and all(i["kind"] == "timing" for i in inputs),
            "Use a DNS timing CSV",
        )
        need(payload["title"].strip() or inputs, "A title or timing sheet is required")
        if kind == "motion":
            proof = row(
                db,
                "SELECT status,result,payload FROM jobs WHERE space=? AND id=? AND workflow='frame'",
                s,
                payload["proof"],
            )
            need(
                proof["status"] == "done"
                and asset(db, s, proof["result"])["review"] == "approved"
                and {**json.loads(proof["payload"]), "proof": None}
                == {**payload, "proof": None},
                "Approve a matching single frame first",
            )
    wall = data["when"] or dt.datetime.now(ZONE).replace(tzinfo=None).isoformat(
        timespec="minutes"
    )
    due = wall_time(wall) if data["when"] else now()
    need(
        due >= now() - 60 and due <= now() + 366 * 86400,
        "Choose a time within the next year",
    )
    fingerprint = canonical([kind, payload, data["when"], data["repeat_days"]])
    j = uid()
    db.execute(
        """INSERT INTO jobs(id,space,workflow,revision,payload,fingerprint,due,repeat_days,wall,runtime,provider,status,created,parent,request_key)
    VALUES(?,?,?,?,?,?,?,?,?,?,'local','queued',?,?,?)""",
        (
            j,
            s,
            kind,
            revision(),
            canonical(payload),
            fingerprint,
            due,
            data["repeat_days"],
            wall,
            data["runtime"],
            now(),
            parent,
            key,
        ),
    )
    reserve(db, s, j, 0, data["limit"])
    event(db, s, kind + " queued")
    return row(db, "SELECT * FROM jobs WHERE id=?", j)


def cancel(db, where="", args=()):
    db.execute(
        "UPDATE jobs SET status='cancelled', finished=? WHERE status IN ('running','queued') "
        + where,
        (now(), *args),
    )
    db.execute(
        "UPDATE ledger SET actual=0 WHERE actual IS NULL AND job IN (SELECT id FROM jobs WHERE status='cancelled' AND provider='local')"
    )
