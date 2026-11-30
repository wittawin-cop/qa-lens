#!/usr/bin/env bash
# Copy the fixture into the run folder and start its server (static files, a failing
# /api/stock and a generated /config.js) on 127.0.0.1:8765.
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
cp -R "$here/files/." .
PY="$(command -v python3 || command -v python)"
nohup "$PY" "$here/../tools/serve_fixture.py" --dir "$(pwd)/buggy-shop" --port 8765 > fixture-server.log 2>&1 &
for _ in $(seq 1 20); do
  curl -s -o /dev/null http://127.0.0.1:8765/ && exit 0
  sleep 0.5
done
echo "fixture server did not start" >&2
exit 1
