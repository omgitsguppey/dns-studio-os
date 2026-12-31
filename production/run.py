"""Entry point executed in a dedicated process group without credentials."""

from .store import ROOT, transaction, row, asset, need, revision
from .media import timing, prepare, path
import hashlib, json, subprocess, sys


def execute(j):
    with transaction(False) as db:
        job = row(db, "SELECT * FROM jobs WHERE id=? AND status='running'", j)
        need(job["revision"] == revision(), "Workflow version changed")
        cfg = json.loads(job["payload"])
        inputs = [asset(db, job["space"], a) for a in cfg["assets"]]
    folder = ROOT / "work" / job["id"]
    folder.mkdir(parents=True, exist_ok=True)
    if job["workflow"] in ("contact", "dataset"):
        name = prepare(job, inputs, folder)
    else:
        cues = [dict(word=cfg["title"], start=0, end=5, role="lead")]
        if inputs:
            raw = path(inputs[0]).read_bytes()
            need(
                hashlib.sha256(raw).hexdigest() == inputs[0]["hash"],
                "Timing checksum mismatch",
            )
            cues = timing(raw)
            for c in cues:
                c["start"] -= cfg["offset"]
                c["end"] -= cfg["offset"]
            need(
                any(c["start"] <= 0 < c["end"] for c in cues),
                "Select a start inside a cue",
            )
        count = 1 if job["workflow"] == "frame" else 24
        (folder / "scene.json").write_text(
            json.dumps(
                dict(cues=cues, width=cfg["width"], frames=count, look=cfg["look"])
            )
        )
        subprocess.run(
            [
                "blender",
                "-b",
                "--factory-startup",
                "--disable-autoexec",
                "--python-exit-code",
                "1",
                "-P",
                __file__.replace("run.py", "scene.py"),
                "--",
                str(folder),
            ],
            check=True,
        )
        name = "0000.png"
        if count > 1:
            name = "proof.mp4"
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-y",
                    "-framerate",
                    "24",
                    "-i",
                    str(folder / "%04d.png"),
                    "-frames:v",
                    "24",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    "-movflags",
                    "+faststart",
                    str(folder / name),
                ],
                check=True,
            )
    (folder / "output").write_text(name)


if __name__ == "__main__":
    execute(sys.argv[1])
