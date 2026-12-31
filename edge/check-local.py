"""Exercise the scheduled monitor with local Wrangler and no provider credentials."""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.request

root = Path(__file__).resolve().parent
wrangler = root / "node_modules/.bin/wrangler"
with tempfile.TemporaryDirectory(prefix="dns-monitor-") as location:
    for filename in ("wrangler.jsonc", "monitor.mjs", "schema.sql"):
        shutil.copyfile(root / filename, Path(location, filename))
    options = dict(
        cwd=location,
        env=dict(PATH=os.environ["PATH"], HOME=location, CI="1",
                 WRANGLER_HIDE_BANNER="true", WRANGLER_SEND_METRICS="false"),
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = str(sock.getsockname()[1])

    def d1(*args):
        output = subprocess.check_output(
            [wrangler, "d1", "execute", "DB", "--local", "--json", *args], **options
        )
        result = json.loads(output)[0]
        if result.get("success") is not True:
            raise RuntimeError("Local D1 command failed")
        return result["results"]

    d1("--file", "schema.sql")
    server = subprocess.Popen(
        [wrangler, "dev", "--local", "--test-scheduled", "--ip", "127.0.0.1",
         "--port", port, "--inspector-port", "0"], **options
    )
    try:
        for _ in range(150):
            if server.poll() is not None:
                raise RuntimeError("Local Worker exited early")
            try:
                with socket.create_connection(("127.0.0.1", int(port)), timeout=1):
                    break
            except OSError:
                time.sleep(0.2)
        else:
            raise TimeoutError("Local Worker startup timed out")
        client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        url = f"http://127.0.0.1:{port}/cdn-cgi/local/scheduled?format=json"
        with client.open(url, timeout=15) as response:
            if response.status != 200:
                raise RuntimeError("Local scheduled event failed")
        for _ in range(8):
            rows = d1("--command", "SELECT outcome, unexpected FROM checks")
            if rows:
                break
            time.sleep(1)
        if rows != [{"outcome": "disconnected", "unexpected": None}]:
            raise RuntimeError(f"Unexpected monitor state: {rows}")
        print("Local Cron → Queue → D1 passed. Missing credentials recorded as disconnected.")
    finally:
        server.terminate()
        server.wait(timeout=10)
