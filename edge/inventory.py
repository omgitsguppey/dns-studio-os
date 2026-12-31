"""Read only Cloudflare metadata. Never authorize spending or provisioning."""
import json
import os
from pathlib import Path
import re
import sys

import httpx

ROOT = Path(__file__).resolve().parent
CONFIG = json.loads((ROOT / "wrangler.jsonc").read_text())


def inventory(client, account, token):
    if not re.fullmatch(r"[a-fA-F0-9]{32}", account) or not token.isprintable() or not token:
        raise ValueError("Invalid account or credential")
    base = "https://api.cloudflare.com/client/v4/accounts/" + account
    targets = (
        ("workers/scripts", "id", CONFIG["name"]),
        ("d1/database", "name", CONFIG["d1_databases"][0]["database_name"]),
        ("queues", "queue_name", CONFIG["queues"]["consumers"][0]["queue"]),
    )
    report = {}
    for path, field, name in targets:
        params = {} if field == "id" else {"name": name}
        if field == "name":
            params["fields"] = "name"
        response = client.get(
            base + "/" + path, headers={"Authorization": "Bearer " + token},
            params=params, follow_redirects=False, timeout=10,
        )
        response.raise_for_status()
        body = response.json()
        items = body["result"]
        if body["success"] is not True or not isinstance(items, list):
            raise ValueError("Invalid metadata")
        if not all(isinstance(item[field], str) for item in items):
            raise ValueError("Missing identifier")
        info = body.get("result_info", {})
        if info.get("total_pages", 1) > 1 or info.get("total_count", len(items)) > len(items):
            raise ValueError("Incomplete metadata")
        report[name] = "found" if any(i[field] == name for i in items) else "not listed"
    return report


def main():
    from production.providers import secret
    try:
        account = secret("cloudflare_account_id")
        token = secret("cloudflare_metadata_read")
        with httpx.Client() as client:
            report = inventory(client, account, token)
    except httpx.HTTPStatusError as error:
        print("Cloudflare metadata request failed. HTTP", error.response.status_code)
        return 1
    except (OSError, ValueError, KeyError, TypeError, AttributeError, httpx.HTTPError):
        print("Cloudflare inventory unverified. Check restricted credentials and connectivity.")
        return 1
    print(json.dumps(report))
    print("Metadata only. Plan, ownership of named resources and budget remain unverified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
