import argparse, json, hashlib, sqlite3, shutil, os
from pathlib import Path
from .store import *
from .providers import RunPod, Drive, receipt
from .media import path


def backup(folder):
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    with (
        closing(sqlite3.connect(ROOT / "studio.db")) as db,
        closing(sqlite3.connect(folder / "studio.db")) as out,
    ):
        db.backup(out)
        files = out.execute("SELECT DISTINCT space,hash FROM assets").fetchall()
    for s, h in files:
        dest = folder / "assets" / s / h
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / "assets" / s / h, dest)
        need(hashlib.sha256(dest.read_bytes()).hexdigest() == h, "Damaged asset")
    (folder / "SHA256SUMS").write_text(
        "".join(
            hashlib.sha256(p.read_bytes()).hexdigest()
            + "  "
            + str(p.relative_to(folder))
            + "\n"
            for p in folder.rglob("*")
            if p.is_file()
        )
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument(
        "action", choices=["audit", "backup", "receipt", "drive"]
    )
    p.add_argument("files", nargs="*", type=Path)
    a = p.parse_args()
    initialize()
    if a.action == "audit":
        unknown = RunPod().audit(set())
        print(len(unknown), "untracked DNS pods. No paid jobs authorized.")
        if unknown:
            raise SystemExit(2)
    if a.action == "backup":
        backup(a.files[0])
    if a.action == "receipt":
        report, log = [json.loads(x.read_text()) for x in a.files]
        pod = report["metadata"]["query"]["podId"]
        result = receipt(report, pod)
        result["events"] = [
            (e["action"], e["time"])
            for e in log["events"]
            if e["resourceType"] == "pod" and e["resourceId"] == pod
        ]
        print(json.dumps(result, indent=2))
    if a.action == "drive":
        for spec in json.loads(a.files[0].read_text()):
            Drive().restore(spec["id"], spec["sha256"], spec["bytes"], ROOT / "cache")
