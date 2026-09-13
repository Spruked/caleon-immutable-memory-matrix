#!/usr/bin/env bash
set -euo pipefail

IMAGE="agnostic-immutable-memory:local"
CONTAINER="agnostic-immutable-memory-test"
PORT="${PORT:-18080}"

cleanup() {
  docker rm -f "$CONTAINER" >/dev/null 2>&1 || true
}
trap cleanup EXIT

echo "==> Running core unit tests"
python -m unittest discover -s tests -v

echo "==> Building container"
docker build -t "$IMAGE" .

echo "==> Starting container on 127.0.0.1:${PORT}"
docker run -d --name "$CONTAINER" -p "127.0.0.1:${PORT}:8000" "$IMAGE" >/dev/null

echo "==> Waiting for health"
python - "$PORT" <<'PY'
import json
import sys
import time
import urllib.request

port = sys.argv[1]
url = f"http://127.0.0.1:{port}/health"
for _ in range(40):
    try:
        with urllib.request.urlopen(url, timeout=1) as response:
            payload = json.load(response)
        if payload.get("status") == "healthy":
            print(json.dumps(payload, indent=2))
            break
    except Exception:
        time.sleep(0.5)
else:
    raise SystemExit("health check failed")
PY

echo "==> Writing, reading, and verifying one record"
python - "$PORT" <<'PY'
import json
import sys
import urllib.request

port = sys.argv[1]
base = f"http://127.0.0.1:{port}"
body = json.dumps({
    "record_type": "system-test",
    "content": {"status": "ok"},
    "metadata": {"source": "test-docker.sh"},
    "writer_id": "docker-smoke-test"
}).encode()

request = urllib.request.Request(
    base + "/records",
    data=body,
    headers={"Content-Type": "application/json"},
    method="POST",
)
with urllib.request.urlopen(request, timeout=3) as response:
    record = json.load(response)

with urllib.request.urlopen(base + "/records/" + record["record_id"], timeout=3) as response:
    reread = json.load(response)
assert reread["record_hash"] == record["record_hash"]

with urllib.request.urlopen(base + "/verify", timeout=3) as response:
    verification = json.load(response)
assert verification["chain_valid"] is True
print(json.dumps(verification, indent=2))
PY

echo "PASS: core tests, container health, append/read, and chain verification"
