#!/usr/bin/env bash
# Copy the fixture and start Mini Booking on 127.0.0.1:8770 (log in mini-booking-server.log).
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
cp -R "$here/files/." .
PY="$(command -v python3 || command -v python)"
nohup "$PY" "$(pwd)/mini-booking/server.py" --port 8770 > mini-booking-server.log 2>&1 &
for _ in $(seq 1 20); do curl -s -o /dev/null http://127.0.0.1:8770/login && exit 0; sleep 0.5; done
echo "Mini Booking did not start" >&2; exit 1
