from .store import *
from .media import register, upload, path, timing
from .providers import secret
import secrets, re, csv
from fastapi import FastAPI, Request, UploadFile, Header, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ConfigDict
from typing import Literal

app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
initialize()
sessions = {}
@app.middleware("http")
async def guard(req: Request, call_next):
    p = req.url.path
    origin = req.headers.get("origin")
    if req.method not in ("GET", "HEAD"):
        if req.headers.get("x-dns-request") != "1" or (
            origin
            and origin != "https://" + req.headers["host"]
            and not (
                req.url.hostname in ("localhost", "127.0.0.1")
                and origin == "http://" + req.headers["host"]
            )
        ):
            return JSONResponse({"detail": "Origin rejected"}, 403)
    if p.startswith("/api/") and p != "/api/session":
        ok = sessions.get(req.cookies.get("dns_session", ""), 0) > now()
        if not ok:
            return JSONResponse({"detail": "Sign in required"}, 401)
    if int(req.headers.get("content-length", "0")) > 34 * 1024**2:
        return JSONResponse({"detail": "Upload limit is 32 MiB"}, 413)
    response = await call_next(req)
    response.headers.update(
        {
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'",
        }
    )
    return response


@app.exception_handler(ValueError)
async def invalid(req, e):
    return JSONResponse({"detail": str(e)[:200]}, 400)


@app.exception_handler(sqlite3.IntegrityError)
async def conflict(req, e):
    return JSONResponse({"detail": "Duplicate job, name or asset"}, 409)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Login(Input):
    password: str = Field(max_length=256)


@app.post("/api/session")
def login(data: Login):
    owner = secret("owner")
    if len(owner) < 32 or not secrets.compare_digest(
        data.password.encode(), owner.encode()
    ):
        raise HTTPException(401, "Invalid key")
    token = secrets.token_urlsafe(32)
    for k, v in list(sessions.items()):
        if v < now():
            sessions.pop(k, None)
    sessions[token] = now() + 43200
    r = JSONResponse({"ok": True})
    r.set_cookie(
        "dns_session",
        token,
        secure=True,
        httponly=True,
        samesite="strict",
        max_age=43200,
    )
    return r


@app.delete("/api/session")
def logout(req: Request):
    sessions.pop(req.cookies.get("dns_session", ""), None)
    r = JSONResponse({"ok": True})
    r.delete_cookie("dns_session")
    return r


class Name(Input):
    name: str = Field(min_length=1, max_length=32)


@app.post("/api/spaces")
def create_space(data: Name):
    with transaction() as db:
        s = uid()
        db.execute(
            "INSERT INTO spaces(id,name,studio) VALUES(?,?,'influencer')",
            (s, data.name),
        )
        return space(db, s)


@app.get("/api/{s}/state")
def state(s: str):
    with transaction(False) as db:
        w = space(db, s)
        jobs = rows(
            db,
            """SELECT jobs.*,actual,reserved FROM jobs JOIN ledger ON job=jobs.id WHERE space=?
        ORDER BY CASE status WHEN 'running' THEN 0 WHEN 'queued' THEN 1 ELSE 2 END,CASE WHEN status='queued' THEN due ELSE -created END LIMIT 250""",
            s,
        )
        for j in jobs:
            j["payload"] = json.loads(j["payload"])
            j.pop("fingerprint")
            checkpoint = ROOT / "work" / j["id"] / "checkpoint"
            if j["status"] == "running":
                try:
                    j["completed"] = int(checkpoint.read_text())
                except (OSError, ValueError):
                    pass
        return dict(
            current=w,
            spaces=rows(db, "SELECT * FROM spaces ORDER BY rowid"),
            jobs=jobs,
            budget=balance(db, s),
            halted=bool(row(db, "SELECT halted FROM settings")["halted"]),
            revision=revision(),
            workflows={
                k: approved(db, s, k) for k, v in WORKFLOWS.items() if v == w["studio"]
            },
            rights=rows(db, "SELECT * FROM rights WHERE space=? ORDER BY id DESC", s),
            assets=rows(
                db,
                "SELECT * FROM assets WHERE space=? ORDER BY created DESC,rowid DESC",
                s,
            ),
            events=rows(
                db, "SELECT * FROM events WHERE space=? ORDER BY id DESC LIMIT 15", s
            ),
        )


class Rights(Input):
    kind: Literal["fictional", "authorized adult", "revoked"]
    evidence: str = Field(min_length=4, max_length=220)


@app.post("/api/{s}/rights")
def rights(s: str, data: Rights):
    with transaction() as db:
        need(space(db, s)["studio"] == "influencer", "Select a talent workspace")
        db.execute(
            "INSERT INTO rights(space,kind,evidence,created) VALUES(?,?,?,?)",
            (s, data.kind, data.evidence, now()),
        )
        if data.kind == "revoked":
            cancel(db, "AND space=?", (s,))
            db.execute("DELETE FROM approvals WHERE space=?", (s,))
        event(db, s, "Identity record changed")
    return {"ok": True, "training": False}


@app.post("/api/{s}/upload")
def ingest(s: str, kind: str, file: UploadFile):
    raw = file.file.read(32 * 1024**2 + 1)
    need(len(raw) <= 32 * 1024**2, "Maximum 32 MiB")
    try:
        with transaction() as db:
            return upload(db, s, file.filename or "asset", kind, raw)
    except (KeyError, OSError, UnicodeError, TypeError, csv.Error) as e:
        raise ValueError("Unsupported image or timing sheet") from e


@app.get("/api/{s}/assets/{a}")
def download(s: str, a: str, view: bool = False):
    with transaction(False) as db:
        item = asset(db, s, a)
    mime = "application/octet-stream"
    if view and item["kind"] in (
        "image",
        "sheet",
        "reference",
        "wardrobe",
        "pose",
        "environment",
        "video",
    ):
        with path(item).open("rb") as f:
            header = f.read(12)
        mime = (
            "video/mp4"
            if item["kind"] == "video"
            else "image/png"
            if header.startswith(b"\x89PNG")
            else "image/webp"
            if header.startswith(b"RIFF")
            else "image/jpeg"
        )
    return FileResponse(
        path(item),
        media_type=mime,
        filename=item["name"],
        content_disposition_type="attachment"
        if mime == "application/octet-stream"
        else "inline",
    )


@app.get("/api/{s}/timing/{a}")
def timings(s: str, a: str):
    with transaction(False) as db:
        item = asset(db, s, a)
    need(item["kind"] == "timing", "Timing sheet required")
    return timing(path(item).read_bytes())


@app.post("/api/{s}/review/{a}")
def review(s: str, a: str, status: Literal["approved", "rejected", "pending"]):
    with transaction() as db:
        asset(db, s, a)
        db.execute("UPDATE assets SET review=? WHERE space=? AND id=?", (status, s, a))
        event(db, s, "Asset " + status)
    return {"ok": True}


@app.post("/api/{s}/approval/{workflow}")
def approve(s: str, workflow: str, version: str, enable: bool):
    with transaction() as db:
        need(
            WORKFLOWS.get(workflow) == space(db, s)["studio"] and version == revision(),
            "Invalid workflow or version",
        )
        if enable:
            db.execute(
                "INSERT OR REPLACE INTO approvals VALUES(?,?,?,?)",
                (s, workflow, version, now()),
            )
        else:
            db.execute(
                "DELETE FROM approvals WHERE space=? AND workflow=?", (s, workflow)
            )
            cancel(db, "AND space=? AND workflow=?", (s, workflow))
        event(db, s, workflow + (" approved" if enable else " revoked"))
    return {"ok": True}


class Payload(Input):
    assets: list[str] = Field(default_factory=list, max_length=32)
    width: Literal[640, 1920, 3840] = 640
    look: str = Field(max_length=20)
    title: str = Field(default="", max_length=24)
    offset: float = Field(default=0, ge=0, le=35999)
    proof: str | None = None


class Job(Input):
    workflow: Literal["frame", "motion", "dataset", "contact"]
    runtime: int = Field(default=300, ge=10, le=3600)
    when: str | None = Field(default=None, max_length=16)
    repeat_days: int = Field(default=0, ge=0, le=365)
    payload: Payload
    provider: Literal["local"] = "local"
    limit: Literal[0] = 0


@app.post("/api/{s}/jobs")
def launch(
    s: str, data: Job, idempotency_key: str = Header(min_length=12, max_length=96)
):
    with transaction() as db:
        return submit(db, s, data.model_dump(), idempotency_key)


@app.post("/api/{s}/cancel/{j}")
def stop_job(s: str, j: str):
    with transaction() as db:
        cancel(db, "AND space=? AND id=?", (s, j))
        return row(db, "SELECT status FROM jobs WHERE id=? AND space=?", j, s)


@app.post("/api/control/{action}")
def control(action: Literal["halt", "resume"]):
    with transaction() as db:
        db.execute("UPDATE settings SET halted=?", (action == "halt",))
        if action == "halt":
            cancel(db)
    return {"ok": True}


app.mount("/", StaticFiles(directory=HERE.parent / "dist", html=True, check_dir=False))
