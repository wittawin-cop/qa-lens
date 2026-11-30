#!/usr/bin/env python3
"""Mini Booking: a tiny multi-role room-booking app for evaluating qa-lens.

    python server.py [--port 8770]

Accounts (test only): see SPEC.md. In-memory data, reset on restart.
"""
from __future__ import annotations

import argparse
import html
import json
import secrets
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

USERS = {
    "admin@acme.test": {"id": 1, "pw": "admin-pass-1", "role": "company_admin", "company": "acme", "name": "Ada Admin"},
    "user1@acme.test": {"id": 2, "pw": "user-pass-1", "role": "user", "company": "acme", "name": "Uma User"},
    "user2@acme.test": {"id": 3, "pw": "user-pass-2", "role": "user", "company": "acme", "name": "Ugo User"},
    "user@globex.test": {"id": 4, "pw": "globex-pass-1", "role": "user", "company": "globex", "name": "Gil Globex"},
}
ROOMS = {"R1": {"name": "Meeting 1", "seats": 4}, "R2": {"name": "Board", "seats": 10}}
BOOKINGS = {
    1: {"id": 1, "owner": 2, "company": "acme", "room": "R1", "seats": 2, "note": "Sprint review", "status": "approved"},
    2: {"id": 2, "owner": 3, "company": "acme", "room": "R2", "seats": 6, "note": "Salary talks", "status": "requested"},
    3: {"id": 3, "owner": 4, "company": "globex", "room": "R1", "seats": 3, "note": "Globex secret plan", "status": "approved"},
}
SESSIONS: dict[str, str] = {}
NEXT = [4]
LOG = []


def log(level, msg):
    LOG.append(f"{time.strftime('%H:%M:%S')} {level} {msg}")
    print(LOG[-1], flush=True)


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · Mini Booking</title><style>body{{font-family:system-ui;margin:24px;max-width:760px}}
input,select,button{{font-size:16px;padding:6px;margin:4px 0}}li{{margin:6px 0}}</style></head><body>
<nav><a href="/bookings">My bookings</a> · <a href="/admin">Admin</a> · <a href="/logout">Log out</a></nav>
<h1>{title}</h1>{body}</body></html>"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    # --- helpers
    def user(self):
        c = SimpleCookie(self.headers.get("Cookie", ""))
        sid = c["sid"].value if "sid" in c else None
        email = SESSIONS.get(sid)
        return USERS.get(email) if email else None

    def send_json(self, code, obj, cookie=None):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_html(self, code, title, body, cookie=None, location=None):
        data = PAGE.format(title=title, body=body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        if location:
            self.send_header("Location", location)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n).decode() if n else ""
        if "json" in (self.headers.get("Content-Type") or ""):
            try:
                return json.loads(raw or "{}")
            except json.JSONDecodeError:
                return {}
        return {k: v[0] for k, v in parse_qs(raw).items()}

    # --- routes
    def do_GET(self):  # noqa: N802
        u = urlparse(self.path)
        me = self.user()
        p = u.path
        if p in ("/", "/login"):
            return self.send_html(200, "Log in", """<form method="post" action="/login">
<label>Email <input name="email" type="email"></label><br><label>Password <input name="password" type="password"></label><br>
<button type="submit">Log in</button></form><p><a href="/forgot">Forgot password?</a></p>""")
        if p == "/forgot":
            return self.send_html(200, "Forgot password", """<form id="f"><label>Email <input id="e" type="email"></label>
<button>Send link</button></form><p id="m" role="status"></p><script>
f.onsubmit=async e=>{e.preventDefault();const r=await fetch('/api/forgot',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email:document.getElementById('e').value})});m.textContent=(await r.json()).message}</script>""")
        if p == "/logout":
            return self.send_html(302, "Bye", "", cookie="sid=; Max-Age=0; Path=/", location="/login")
        if p == "/bookings":
            if not me:
                return self.send_html(302, "Login", "", location="/login")
            rooms = "".join(f'<option value="{k}">{v["name"]} ({v["seats"]} seats)</option>' for k, v in ROOMS.items())
            return self.send_html(200, "My bookings", f"""<p>Signed in as {html.escape(me['name'])}</p>
<form id="nb"><select id="room">{rooms}</select> <label>Seats <input id="seats" type="number" min="1" max="10" value="1"></label>
<label>Note <input id="note" maxlength="60"></label> <button>Book</button></form><ul id="list"></ul>
<script>
async function load(){{const r=await fetch('/api/bookings');const d=await r.json();
list.innerHTML=d.map(b=>`<li>#${{b.id}} ${{b.room}} · ${{b.seats}} seats · ${{b.note}} · <b>${{b.status}}</b>
<button onclick="act(${{b.id}},'cancel')">Cancel</button></li>`).join('')}}
async function act(id,a){{await fetch(`/api/bookings/${{id}}/${{a}}`,{{method:'POST'}});load()}}
nb.onsubmit=async e=>{{e.preventDefault();const s=+seats.value;if(s<1||s>10){{alert('1-10 seats');return}}
await fetch('/api/bookings',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{room:room.value,seats:s,note:note.value}})}});load()}};
load();fetch('/api/bookings/1');</script>""")
        if p == "/admin":
            if not me or me["role"] != "company_admin":
                return self.send_html(403, "Forbidden", "<p>Admins only.</p>")
            return self.send_html(200, "Approvals", """<ul id="q"></ul><h2>Users</h2><ul id="u"></ul><script>
async function load(){const r=await fetch('/api/bookings?all=1');const d=await r.json();
q.innerHTML=d.filter(b=>b.status==='requested').map(b=>`<li>#${b.id} ${b.room} ${b.seats} seats: ${b.note}
<button onclick="ap(${b.id})">Approve</button></li>`).join('')||'<li>Nothing to approve</li>';
const us=await (await fetch('/api/admin/users')).json();u.innerHTML=us.map(x=>`<li>${x.name} ${x.email}</li>`).join('')}
async function ap(id){await fetch(`/api/bookings/${id}/approve`,{method:'POST'});load()}load();</script>""")
        if p == "/api/bookings":
            if not me:
                return self.send_json(401, {"error": "login"})
            if parse_qs(u.query).get("all") and me["role"] == "company_admin":
                rows = [b for b in BOOKINGS.values() if b["company"] == me["company"]]
            else:
                rows = [b for b in BOOKINGS.values() if b["owner"] == me["id"]]
            return self.send_json(200, rows)
        if p.startswith("/api/bookings/"):
            if not me:
                return self.send_json(401, {"error": "login"})
            try:
                b = BOOKINGS[int(p.rsplit("/", 1)[1])]
            except (ValueError, KeyError):
                return self.send_json(404, {"error": "not found"})
            return self.send_json(200, b)
        if p == "/api/admin/users":
            if not me:
                return self.send_json(401, {"error": "login"})
            return self.send_json(200, [{"name": v["name"], "email": k, "role": v["role"]}
                                        for k, v in USERS.items() if v["company"] == me["company"]])
        return self.send_json(404, {"error": "not found"})

    def do_POST(self):  # noqa: N802
        p = urlparse(self.path).path
        me = self.user()
        data = self.body()
        if p == "/login":
            acct = USERS.get(data.get("email", ""))
            if acct and acct["pw"] == data.get("password"):
                sid = secrets.token_hex(16)
                SESSIONS[sid] = data["email"]
                dest = "/admin" if acct["role"] == "company_admin" else "/bookings"
                return self.send_html(302, "OK", "", cookie=f"sid={sid}; Path=/", location=dest)
            log("WARN", f"failed login for {data.get('email')}")
            return self.send_html(401, "Log in", "<p>Wrong email or password.</p><p><a href='/login'>Try again</a></p>")
        if p == "/api/forgot":
            if data.get("email") in USERS:
                return self.send_json(200, {"message": "We sent a reset link to your email."})
            return self.send_json(404, {"message": "No account with that email."})
        if not me:
            return self.send_json(401, {"error": "login"})
        if p == "/api/bookings":
            room = ROOMS.get(data.get("room"))
            if not room:
                return self.send_json(400, {"error": "room"})
            seats = int(data.get("seats") or 0)
            if seats > room["seats"]:
                return self.send_json(400, {"error": "too many seats"})
            b = {"id": NEXT[0], "owner": me["id"], "company": me["company"], "room": data["room"], "seats": seats,
                 "note": str(data.get("note", "")), "status": "requested"}
            BOOKINGS[b["id"]] = b
            NEXT[0] += 1
            return self.send_json(201, b)
        parts = p.strip("/").split("/")
        if len(parts) == 4 and parts[:2] == ["api", "bookings"]:
            b = BOOKINGS.get(int(parts[2])) if parts[2].isdigit() else None
            if not b:
                return self.send_json(404, {"error": "not found"})
            if parts[3] == "approve":
                b["status"] = "approved"
                return self.send_json(200, b)
            if parts[3] == "cancel":
                if b["owner"] != me["id"] and me["role"] != "company_admin":
                    return self.send_json(403, {"error": "not yours"})
                b["status"] = "cancelled"
                return self.send_json(200, b)
            if parts[3] == "checkin":
                if b["status"] != "approved":
                    log("ERROR", f"check-in on {b['status']} booking {b['id']}")
                    return self.send_json(200, b)
                b["status"] = "checked_in"
                return self.send_json(200, b)
        return self.send_json(404, {"error": "not found"})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8770)
    a = ap.parse_args()
    print(f"Mini Booking on http://127.0.0.1:{a.port}/", flush=True)
    ThreadingHTTPServer(("127.0.0.1", a.port), H).serve_forever()


if __name__ == "__main__":
    main()
