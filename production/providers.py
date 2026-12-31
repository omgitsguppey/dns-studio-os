"""Financial boundary. Read-only drivers. No provision, deposit or mutation method."""

from decimal import Decimal as D, ROUND_CEILING
from dataclasses import dataclass
from pathlib import Path
import httpx, os
from .store import need


@dataclass(frozen=True)
class Quote:
    hourly: D
    runtime: int
    setup: int
    shutdown: int
    disk_gb: int
    disk_month: D
    transfer: D
    api: D
    extra: D

    def micros(self):
        need(all(v >= 0 for v in self.__dict__.values()), "Negative cost")
        need(self.runtime > 0, "Missing runtime")
        duration = D(self.runtime + self.setup + self.shutdown) / 3600
        # Conservative 28-day month. No rounding down.
        cost = (
            duration * (self.hourly + self.disk_month * self.disk_gb / 672)
            + self.transfer
            + self.api
            + self.extra
        )
        return int((cost * 1_000_000).to_integral_value(rounding=ROUND_CEILING))


def receipt(data, pod):
    records = data["records"]
    need(
        records
        and not data["pagination"]["hasNextPage"]
        and len(records) == data["pagination"]["total"],
        "Incomplete receipt",
    )
    seen = set()
    totals = {k: D(0) for k in ("gpuAmount", "cpuAmount", "diskAmount", "totalAmount")}
    ms = 0
    for r in records:
        k = r["startTime"], r["endTime"]
        need(
            r["podId"] == pod and k not in seen and k[0] < k[1],
            "Mismatched or repeated billing bucket",
        )
        seen.add(k)
        ms += r["timeBilledMs"]
        for field in totals:
            v = D(str(r[field]))
            need(v.is_finite() and v >= 0, "Invalid charge")
            totals[field] += v
        need(
            abs(
                sum(D(str(r[f])) for f in ("gpuAmount", "cpuAmount", "diskAmount"))
                - D(str(r["totalAmount"]))
            )
            < D("0.000001"),
            "Components differ",
        )
    for k, v in totals.items():
        need(
            abs(v - D(str(data["metadata"]["totals"][k]))) < D("0.000001"),
            "Provider totals differ",
        )
    return dict(seconds=ms / 1000, **{k: str(v) for k, v in totals.items()})


def secret(name):
    p = Path(os.environ.get("DNS_SECRETS", "/run/secrets")) / name
    need(
        p.is_file() and not p.stat().st_mode & 0o077,
        "Missing or unsafe secret permissions",
    )
    return p.read_text().strip()


class RunPod:
    def get(self, route, **params):
        need(route in ("pods", "billing/pods"), "Unsupported request")
        r = httpx.get(
            "https://api.runpod.io/v2/" + route,
            headers={"Authorization": "Bearer " + secret("runpod_read")},
            params=params,
            timeout=15,
            trust_env=False,
        )
        need(r.status_code not in (401, 403), "Renew the read-only RunPod credential")
        r.raise_for_status()
        return r.json()

    def audit(self, known):
        found = []
        cursor = None
        while True:
            page = self.get("pods", **({"cursor": cursor} if cursor else {}))
            for p in page["pods"]:
                if p["name"].startswith("dns-os-") and p["id"] not in known:
                    found.append(p["id"])
            if not page["pagination"]["hasNextPage"]:
                return found
            cursor = page["pagination"]["nextCursor"]
            need(cursor, "Missing cursor")

    def billed(self, pod, start, end):
        return receipt(
            self.get(
                "billing/pods",
                podId=pod,
                startTime=start,
                endTime=end,
                bucketSize="hour",
            ),
            pod,
        )


class Drive:
    """Read only, stream approved Drive files into a checksum-addressed cache."""

    def refresh(self):
        r = httpx.post(
            "https://oauth2.googleapis.com/token",
            data=dict(
                grant_type="refresh_token",
                client_id=secret("drive_client_id"),
                client_secret=secret("drive_client_secret"),
                refresh_token=secret("drive_refresh"),
            ),
            timeout=15,
            trust_env=False,
        )
        need(
            r.status_code == 200,
            "Google access expired or revoked. Reauthorize the Drive connection.",
        )
        return r.json()["access_token"]

    def restore(self, file_id, expected, size, root):
        import hashlib, re

        need(
            re.fullmatch("[a-f0-9]{64}", expected)
            and re.fullmatch("[A-Za-z0-9_-]+", file_id)
            and 0 < size <= 32 * 1024**3,
            "Invalid manifest",
        )
        root.mkdir(exist_ok=True, parents=True)
        target = root / expected
        tmp = target.with_suffix(".part")

        def valid(p):
            if not p.exists() or p.stat().st_size != size:
                return False
            with p.open("rb") as f:
                return hashlib.file_digest(f, "sha256").hexdigest() == expected

        if valid(target):
            return target
        if tmp.exists() and tmp.stat().st_size >= size:
            tmp.unlink()
        for attempt in range(2):
            start = tmp.stat().st_size if tmp.exists() else 0
            headers = {
                "Authorization": "Bearer " + self.refresh(),
                "Range": f"bytes={start}-",
                "Accept-Encoding": "identity",
            }
            with httpx.stream(
                "GET",
                "https://www.googleapis.com/drive/v3/files/" + file_id,
                params={"alt": "media"},
                headers=headers,
                timeout=60,
                trust_env=False,
            ) as r:
                if r.status_code == 401 and not attempt:
                    continue
                need(
                    r.status_code in (200, 206),
                    "Drive file unavailable or unauthorized",
                )
                if r.status_code == 206:
                    need(
                        r.headers.get("Content-Range", "").startswith(
                            f"bytes {start}-"
                        ),
                        "Invalid range",
                    )
                with tmp.open("ab" if r.status_code == 206 else "wb") as out:
                    for chunk in r.iter_bytes(1024 * 1024):
                        need(out.tell() + len(chunk) <= size, "Size mismatch")
                        out.write(chunk)
                break
        need(valid(tmp), "File incomplete or checksum mismatch")
        tmp.replace(target)
        return target
