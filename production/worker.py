"""Single-host scheduler. Run independently of the web process."""

from .store import *
from .media import register
import fcntl, signal, shutil, subprocess, sys


def allowed(db, j):
    if j["revision"] != revision() or not approved(db, j["space"], j["workflow"]):
        return False
    if j["workflow"] == "motion":
        p = json.loads(j["payload"])["proof"]
        proof = row(db, "SELECT result FROM jobs WHERE id=? AND space=?", p, j["space"])
        return asset(db, j["space"], proof["result"])["review"] == "approved"
    return True


def claim():
    with transaction() as db:
        if row(db, "SELECT halted FROM settings")["halted"]:
            return
        r = db.execute(
            "SELECT * FROM jobs WHERE status='queued' AND due<=? ORDER BY due,created LIMIT 1",
            (now(),),
        ).fetchone()
        if not r:
            return
        j = dict(r)
        if not allowed(db, j):
            cancel(db, "AND id=?", (j["id"],))
            event(db, j["space"], "Approval expired. Job cancelled.")
            return
        db.execute(
            "UPDATE jobs SET status='running',started=coalesce(started,?) WHERE id=?",
            (now(), j["id"]),
        )
        return row(db, "SELECT * FROM jobs WHERE id=?", j["id"])


def active(j):
    with transaction(False) as db:
        return row(db, "SELECT status FROM jobs WHERE id=?", j["id"])[
            "status"
        ] == "running" and allowed(db, j)


def finish(j, error=None):
    ident, s = j["id"], j["space"]
    folder = ROOT / "work" / ident
    with transaction() as db:
        if row(db, "SELECT status FROM jobs WHERE id=?", ident)["status"] != "running":
            return
        if not allowed(db, j):
            error = "Approval revoked"
        result = None
        if not error:
            p = folder / (folder / "output").read_text()
            k = {".jpg": "sheet", ".png": "image", ".mp4": "video", ".zip": "dataset"}[
                p.suffix
            ]
            result = register(
                db, s, j["workflow"] + "-" + ident[:8] + p.suffix, k, p.read_bytes()
            )["id"]
        status = "failed" if error else "done"
        db.execute(
            "UPDATE jobs SET status=?,result=?,error=?,finished=? WHERE id=?",
            (status, result, error, now(), ident),
        )
        db.execute(
            "UPDATE ledger SET actual=0,receipt=? WHERE job=?",
            ("local:" + ident, ident),
        )
        event(db, s, j["workflow"] + " " + status)
        if j["repeat_days"] and not error:
            wall, _ = next_wall(j["wall"], j["repeat_days"], now())
            try:
                submit(
                    db,
                    s,
                    {
                        **j,
                        "limit": 0,
                        "payload": json.loads(j["payload"]),
                        "when": wall,
                    },
                    uid(),
                    ident,
                )
            except (ValueError, sqlite3.IntegrityError):
                event(db, s, "Recurrence paused. Check schedule or approval.")


def stop(proc):
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    proc.wait()


def tick():
    j = claim()
    if not j:
        return False
    folder = ROOT / "work" / j["id"]
    folder.mkdir(parents=True, exist_ok=True)
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(folder),
        "DNS_DATA": str(ROOT),
        "OMP_NUM_THREADS": "4",
        "LANG": "C.UTF-8",
    }
    deadline = j["started"] + j["runtime"]
    proc = None
    try:
        remaining = deadline - now()
        if remaining <= 0:
            raise TimeoutError()
        # GNU timeout enforces the remaining wall-clock limit even after supervisor failure.
        with (folder / "run.log").open("ab") as log:
            proc = subprocess.Popen(
                [
                    "timeout",
                    "-k",
                    "3",
                    str(remaining),
                    sys.executable,
                    "-m",
                    "production.run",
                    j["id"],
                ],
                cwd=HERE.parent,
                env=env,
                start_new_session=True,
                stdout=log,
                stderr=log,
            )
            (folder / "pid").write_text(str(proc.pid))
            while proc.poll() is None:
                if now() >= deadline:
                    raise TimeoutError()
                if not active(j):
                    stop(proc)
                    finish(j, "Cancelled by owner")
                    return True
                time.sleep(0.25)
            if proc.returncode in (124, 137):
                raise TimeoutError()
            if proc.returncode:
                raise RuntimeError()
        finish(j)
        shutil.rmtree(folder, ignore_errors=True)
    except TimeoutError:
        finish(j, "Runtime limit reached")
    except Exception:
        finish(j, "Processing failed. Check input and private run log.")
    finally:
        if proc and proc.poll() is None:
            stop(proc)
    return True


def recover():
    with transaction() as db:
        for j in rows(db, "SELECT * FROM jobs WHERE status='running'"):
            pid = ROOT / "work" / j["id"] / "pid"
            if pid.exists():
                try:
                    n = int(pid.read_text())
                    cmd = Path(f"/proc/{n}/cmdline").read_bytes().split(b"\0")
                    if (
                        j["id"].encode() in cmd
                        and b"production.run" in cmd
                        and os.getpgid(n) == n
                    ):
                        os.killpg(n, signal.SIGKILL)
                except (OSError, ValueError):
                    pass
            db.execute("UPDATE jobs SET status='queued' WHERE id=?", (j["id"],))
            event(db, j["space"], "Interrupted job requeued with original deadline")


def main():
    initialize()
    lock = (ROOT / "worker.lock").open("w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    recover()
    while True:
        if not tick():
            time.sleep(1)


if __name__ == "__main__":
    main()
