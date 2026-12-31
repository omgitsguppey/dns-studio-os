import tempfile, os, unittest, threading, io
from concurrent.futures import ThreadPoolExecutor

sandbox = tempfile.TemporaryDirectory()
os.environ["DNS_DATA"] = sandbox.name
os.environ["DNS_SECRETS"] = sandbox.name
from production.store import *
from production.api import app
from production.worker import tick, claim, recover
from production.providers import Quote, D, receipt
from production.cli import backup
from fastapi.testclient import TestClient
from PIL import Image


class TestStudio(unittest.TestCase):
    def setUp(self):
        for suffix in ("", "-wal", "-shm"):
            (ROOT / ("studio.db" + suffix)).unlink(missing_ok=True)
        initialize()
        password = uid()
        key = ROOT / "owner"
        key.write_text(password)
        key.chmod(0o600)
        self.client = TestClient(
            app, base_url="https://testserver", headers={"x-dns-request": "1"}
        )
        assert (
            self.client.post("/api/session", json={"password": password}).status_code
            == 200
        )
        self.job = dict(workflow="frame", payload={"title": "DNS", "look": "amber"})
        self.key = uid()

    def post(self, name, data=None, key=None):
        return self.client.post(
            "/api/" + name, json=data, headers={"idempotency-key": key or self.key}
        )

    def approve(self, w="frame", s="dns"):
        self.assertEqual(
            self.post(f"{s}/approval/{w}?version={revision()}&enable=true").status_code,
            200,
        )

    def test_auth(self):
        c = TestClient(app)
        self.assertEqual(c.get("/api/dns/state").status_code, 401)
        self.assertEqual(c.post("/api/control/halt").status_code, 403)
        self.assertEqual(
            self.client.post(
                "/api/control/halt", headers={"origin": "https://elsewhere.invalid"}
            ).status_code,
            403,
        )
        self.client.delete("/api/session")
        self.assertEqual(self.client.get("/api/dns/state").status_code, 401)

    def test_guards(self):
        self.assertEqual(self.post("dns/jobs", self.job).status_code, 400)
        self.approve()
        for patch in [
            dict(provider="runpod"),
            dict(limit=1),
            dict(runtime=4000),
            dict(price=-10),
        ]:
            self.assertEqual(self.post("dns/jobs", self.job | patch).status_code, 422)
        self.assertEqual(self.post("profile1/jobs", self.job).status_code, 400)
        self.assertEqual(
            self.post("dns/jobs", self.job).json()["id"],
            self.post("dns/jobs", self.job).json()["id"],
        )
        self.assertEqual(self.post("dns/jobs", self.job, uid()).status_code, 409)
        self.post("control/halt")
        self.assertFalse(tick())
        self.assertEqual(self.post("dns/jobs", self.job, uid()).status_code, 400)
        with transaction() as db:
            self.assertEqual(balance(db, "dns")["available"], 0)
            with self.assertRaises(ValueError):
                reserve(db, "dns", "test", 1, 1)

    def test_no_unreviewed_motion(self):
        self.approve("motion")
        self.assertEqual(
            self.post("dns/jobs", self.job | dict(workflow="motion")).status_code, 400
        )

    def test_recovery(self):
        self.approve()
        self.post("dns/jobs", self.job)
        first = claim()
        self.assertIsNone(claim())
        recover()
        second = claim()
        self.assertEqual(
            (first["id"], first["started"]), (second["id"], second["started"])
        )

    def test_concurrency(self):
        self.approve()
        with ThreadPoolExecutor(4) as pool:
            codes = list(
                pool.map(
                    lambda i: self.post("dns/jobs", self.job, uid()).status_code,
                    range(4),
                )
            )
        self.assertEqual(sorted(codes), [200, 409, 409, 409])

    def test_dst(self):
        with self.assertRaises(ValueError):
            wall_time("2026-03-08T02:30")
        self.assertEqual(
            wall_time("2026-03-08T10:00") - wall_time("2026-03-07T10:00"), 23 * 3600
        )
        self.assertEqual(next_wall("2026-03-07T02:30", 1, 0)[0], "2026-03-09T02:30")
        self.assertEqual(
            wall_time("2026-11-01T02:30") - wall_time("2026-11-01T01:30"), 7200
        )

    def test_ancillary(self):
        quote = Quote(
            D("0.89"), 1800, 300, 60, 192, D("0.1"), D(".05"), D(".02"), D(".01")
        )
        self.assertEqual(quote.micros(), 631143)

    def test_image_pipeline(self):
        stream = io.BytesIO()
        Image.new("RGB", (512, 512), "orange").save(stream, format="PNG")

        def put():
            return self.client.post(
                "/api/profile1/upload?kind=reference",
                files={"file": ("test.png", stream.getvalue())},
            ).json()["id"]

        i = put()
        self.assertEqual(i, put())
        self.assertEqual(self.client.get("/api/profile2/assets/" + i).status_code, 400)
        self.approve("contact", "profile2")
        data = dict(
            workflow="contact", payload=dict(assets=[i], look="studio"), repeat_days=7
        )
        self.assertEqual(self.post("profile2/jobs", data).status_code, 400)
        self.approve("contact", "profile1")
        self.assertEqual(self.post("profile1/jobs", data).status_code, 200)
        self.assertTrue(tick())
        report = self.client.get("/api/profile1/state").json()
        self.assertEqual([j["status"] for j in report["jobs"]], ["queued", "done"])
        self.assertEqual(report["jobs"][1]["actual"], 0)
        self.assertEqual(report["assets"][0]["kind"], "sheet")
        self.post("profile1/rights", dict(kind="revoked", evidence="Owner withdrawal"))
        self.assertFalse(
            self.client.get("/api/profile1/state").json()["workflows"]["contact"]
        )
        dest = ROOT / "copy"
        backup(dest)
        self.assertTrue((dest / "SHA256SUMS").exists())

    def test_timing(self):
        from production.media import timing

        c = timing(
            b"word,voice_design,word_start_seconds,word_end_seconds\nhello,lead,0,1\nreply,answer,0.5,1.6"
        )
        self.assertGreater(c[0]["end"], c[1]["start"])

    def test_running_emergency_stop(self):
        # Submit a real frame, wait until the subprocess starts, then halt.
        self.approve()
        j = self.post("dns/jobs", self.job).json()
        marker = ROOT / "work" / j["id"] / "pid"
        with ThreadPoolExecutor(1) as pool:
            task = pool.submit(tick)
            for _ in range(100):
                if marker.exists():
                    break
                time.sleep(0.05)
            self.assertTrue(marker.exists())
            self.post("control/halt")
            self.assertTrue(task.result(timeout=6))
        status = self.client.get("/api/dns/state").json()
        self.assertTrue(status["halted"])
        self.assertEqual(status["jobs"][0]["status"], "cancelled")
        self.assertFalse(status["assets"])
        with self.assertRaises(ProcessLookupError):
            os.kill(int(marker.read_text()), 0)

    def test_scheduled_admission(self):
        self.approve()
        wall = (
            (dt.datetime.now(ZONE) + dt.timedelta(hours=4))
            .replace(tzinfo=None)
            .isoformat(timespec="minutes")
        )
        j = self.post("dns/jobs", self.job | dict(when=wall)).json()
        self.assertEqual(j["status"], "queued")
        self.assertIsNone(claim())
        self.assertEqual(
            self.post("dns/jobs", self.job | dict(when=wall), uid()).status_code, 409
        )
        self.assertEqual(
            self.post("dns/cancel/" + j["id"]).json()["status"], "cancelled"
        )
