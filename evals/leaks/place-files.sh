#!/usr/bin/env bash
# Copy only the spec into the run folder (the backend stays outside it) and start
# Leaky Notes on 127.0.0.1:8790 (log in leaky-notes-server.log).
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
cp -R "$here/files/." .
PY="$(command -v python3 || command -v python)"
nohup "$PY" "$here/backend/server.py" --port 8790 > leaky-notes-server.log 2>&1 &
for _ in $(seq 1 20); do curl -s -o /dev/null http://127.0.0.1:8790/ && exit 0; sleep 0.5; done
echo "Leaky Notes did not start" >&2; exit 1
