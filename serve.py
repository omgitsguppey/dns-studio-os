"""Launch the API and an independent persistent job loop on one private host."""

import os, sys, subprocess, signal, time
from production.store import initialize

initialize()
procs = [
    subprocess.Popen([sys.executable, "-m", *cmd])
    for cmd in [
        ["production.worker"],
        [
            "uvicorn",
            "production.api:app",
            "--host",
            os.getenv("DNS_BIND", "127.0.0.1"),
            "--port",
            "3000",
            "--no-access-log",
        ],
    ]
]


def stop(*args):
    for p in procs:
        p.terminate()
    for p in procs:
        p.wait()
    raise SystemExit(0)


signal.signal(signal.SIGTERM, stop)
try:
    while all(p.poll() is None for p in procs):
        time.sleep(1)
finally:
    stop()
