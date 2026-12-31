#!/bin/bash
set -eu
mkdir -p .runtime
export DNS_DATA="$(mktemp -d "$PWD/.runtime/test.XXXXXX")"
export DNS_SECRETS="$DNS_DATA"
echo "$DNS_DATA"
python -c "import secrets; print(secrets.token_hex(32))" >"$DNS_DATA/owner"
chmod 600 "$DNS_DATA/owner"
python -m uvicorn production.api:app --port 3041 >"$DNS_DATA/server.log" 2>&1 &
server=$!
python -m production.worker >"$DNS_DATA/worker.log" 2>&1 &
worker=$!
trap 'kill "$server" "$worker" || true' EXIT
sleep 2
node tests/mobile.mjs
unzip -t "$DNS_DATA/dataset.zip"
