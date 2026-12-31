"""Real isolated CPU smoke run. No user data or live approval state."""

from production.store import *
from production.worker import tick
from production.media import path
import shutil

assert ROOT.name == "smoke-private"
Path("../deliverables").mkdir(exist_ok=True)
initialize()
for look in ["amber", "nocturne", "pearl"]:
    data = dict(
        workflow="frame",
        when=None,
        limit=0,
        runtime=360,
        provider="local",
        repeat_days=0,
        payload=dict(
            title="DNS", look=look, proof=None, offset=0, width=640, assets=[]
        ),
    )
    with transaction() as db:
        for wk in ("frame", "motion"):
            db.execute(
                "INSERT OR REPLACE INTO approvals VALUES(?,?,?,?)",
                ("dns", wk, revision(), now()),
            )
        j = submit(db, "dns", data, uid())
    assert tick()
    with transaction() as db:
        job = row(db, "SELECT * FROM jobs WHERE id=?", j["id"])
        print(look, job["status"], job["finished"] - job["started"], flush=True)
        assert job["status"] == "done", job
        shutil.copyfile(
            path(asset(db, "dns", job["result"])), "public/" + look + ".png"
        )
        if look == "amber":
            db.execute(
                "UPDATE assets SET review='approved' WHERE id=?", (job["result"],)
            )
            data["workflow"] = "motion"
            data["payload"]["proof"] = job["id"]
            movie = data
with transaction() as db:
    j = submit(db, "dns", movie, uid())
assert tick()
with transaction() as db:
    job = row(db, "SELECT * FROM jobs WHERE id=?", j["id"])
    print("motion", job["status"], job["finished"] - job["started"])
    assert job["status"] == "done", job
    shutil.copyfile(
        path(asset(db, "dns", job["result"])), "../deliverables/DNS-motion-proof.mp4"
    )
