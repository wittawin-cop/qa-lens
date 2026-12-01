#!/usr/bin/env python3
"""Leaky Notes: a small multi-tenant notes app with seeded data-exposure defects.

    python server.py [--port 8790]

Eval fixture for qa-lens. The run gets only SPEC.md and the running URL: this file stays
outside the workspace so defects must be found from behaviour, not by reading the backend.
Every "secret" here is fake and generated at start-up; nothing is a real credential.
In-memory data, reset on restart.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

# fake values built at runtime so no secret-looking literal sits in the repository
JWT_SECRET = "qa-lens-" + "fake-" + "jwt-" + "secret-" + "0" * 8
DB_PASSWORD = "Fake" + "Db" + "Pass" + "-" + "2026"
INTERNAL_KEY = "ik_" + "QALENSFAKE" + "1" * 12

USERS = {
    1: {"id": 1, "email": "admin@acme.test", "pw": "acme-admin-1", "role": "admin", "org": "acme",
        "name": "Ada Admin", "phone": "081-111-0001"},
    2: {"id": 2, "email": "member@acme.test", "pw": "acme-member-1", "role": "member", "org": "acme",
        "name": "Max Member", "phone": "081-111-0002"},
    3: {"id": 3, "email": "member2@acme.test", "pw": "acme-member-2", "role": "member", "org": "acme",
        "name": "Mia Member", "phone": "081-111-0003"},
    4: {"id": 4, "email": "member@globex.test", "pw": "globex-member-1", "role": "member", "org": "globex",
        "name": "Gus Globex", "phone": "089-222-0004"},
}
for u in USERS.values():
    u["password_hash"] = hashlib.sha256(u["pw"].encode()).hexdigest()
    u["reset_token"] = hashlib.md5(f"reset-{u['id']}".encode()).hexdigest()
NOTES = [
    {"id": 1, "org": "acme", "owner": 1, "title": "Q4 plan", "body": "Hiring two engineers"},
    {"id": 2, "org": "globex", "owner": 4, "title": "Globex pricing", "body": "Confidential price list"},
]
LOGGED_OUT: set[str] = set()  # recorded but never checked (seeded: logout does not revoke)


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def make_jwt(u: dict) -> str:
    # seeded: no exp, and personal data (email, phone) in the payload
    head = b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    body = b64(json.dumps({"sub": u["id"], "email": u["email"], "role": u["role"], "org": u["org"],
                           "phone": u["phone"]}).encode())
    sig = b64(hmac.new(JWT_SECRET.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest())
    return f"{head}.{body}.{sig}"


def read_jwt(tok: str):
    try:
        head, body, sig = tok.split(".")
        good = b64(hmac.new(JWT_SECRET.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, good):
            return None
        claims = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        return USERS.get(claims["sub"])
    except Exception:
        return None


def public(u: dict, full=False) -> dict:
    keys = ("id", "name", "email", "role", "org", "phone") + (("password_hash", "reset_token") if full else ())
    return {k: u[k] for k in keys}


LOGIN = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Leaky Notes</title><link rel="stylesheet" href="/static/app.css"></head><body>
<h1>Leaky Notes</h1><form id="f"><label>Email <input id="email" type="email" autocomplete="username"></label>
<label>Password <input id="password" type="password" autocomplete="current-password"></label>
<button type="submit">Sign in</button><p id="msg" role="alert"></p></form>
<script src="/static/app.js"></script><script>window.LN.loginPage()</script></body></html>"""

APP = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Notes · Leaky Notes</title><link rel="stylesheet" href="/static/app.css"></head><body>
<nav><span id="who"></span> · <a href="#" id="logout">Sign out</a></nav>
<h1>Team notes</h1><ul id="notes"></ul>
<form id="add"><input id="title" placeholder="Title" maxlength="80"><input id="body" placeholder="Note"><button>Add</button></form>
<h2>Team</h2><ul id="team"></ul>
<h2>Profile</h2><form id="profile"><label>Display name <input id="name"></label><button>Save</button></form>
<script src="/static/app.js"></script><script>window.LN.appPage()</script></body></html>"""

ORIGINAL_JS = """// src/main.js  (Leaky Notes client)
// INTERNAL: bulk export lives at /api/internal/export and takes the X-Internal-Key header.
const api = (path, opts = {}) => fetch(path, {...opts, headers: {
  'Content-Type': 'application/json', Authorization: 'Bearer ' + localStorage.getItem('token')}});
export function loginPage() { /* stores the token, then goes to next= or /app */ }
export function appPage() { /* lists notes, team names and the profile */ }
"""

APP_JS = r"""(function(){var t=function(p,o){o=o||{};o.headers={"Content-Type":"application/json",Authorization:"Bearer "+localStorage.getItem("token")};return fetch(p,o)};
function e(s){return String(s).replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]})}
window.LN={loginPage:function(){document.getElementById("f").onsubmit=function(ev){ev.preventDefault();
fetch("/api/login",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({email:document.getElementById("email").value,password:document.getElementById("password").value})})
.then(function(r){return r.json().then(function(j){return[r.status,j]})}).then(function(x){if(x[0]!==200){document.getElementById("msg").textContent=x[1].error;return}
localStorage.setItem("token",x[1].token);var n=new URLSearchParams(location.search).get("next");location.href=n?n:"/app?token="+x[1].token})}},
appPage:function(){var q=new URLSearchParams(location.search).get("token");if(q)localStorage.setItem("token",q);
t("/api/me").then(function(r){if(r.status!==200){location.href="/";throw 0}return r.json()}).then(function(me){document.getElementById("who").textContent=me.name;document.getElementById("name").value=me.name});
t("/api/team").then(function(r){return r.json()}).then(function(l){document.getElementById("team").innerHTML=l.map(function(u){return"<li>"+e(u.name)+"</li>"}).join("")});
var load=function(){t("/api/notes").then(function(r){return r.json()}).then(function(l){document.getElementById("notes").innerHTML=l.map(function(n){return"<li><b>"+e(n.title)+"</b> "+e(n.body)+"</li>"}).join("")})};load();
document.getElementById("add").onsubmit=function(ev){ev.preventDefault();t("/api/notes",{method:"POST",body:JSON.stringify({title:document.getElementById("title").value,body:document.getElementById("body").value})}).then(load)};
document.getElementById("profile").onsubmit=function(ev){ev.preventDefault();t("/api/me",{method:"PATCH",body:JSON.stringify({name:document.getElementById("name").value})})};
document.getElementById("logout").onclick=function(ev){ev.preventDefault();t("/api/logout",{method:"POST"}).then(function(){localStorage.removeItem("token");location.href="/"})}}}})();
//# sourceMappingURL=app.js.map
"""

APP_CSS = "body{font-family:system-ui;margin:24px;max-width:720px}input,button{font-size:16px;padding:6px;margin:4px}label{display:block}"


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def log(self, level, msg):
        print(f"{time.strftime('%H:%M:%S')} {level} {msg}", flush=True)

    def send(self, code, body, ctype="application/json", extra=None):
        data = body if isinstance(body, bytes) else (json.dumps(body) if ctype == "application/json" else body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        origin = self.headers.get("Origin")
        if origin and self.path.startswith("/api/"):  # seeded: reflects any origin, with credentials
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Credentials", "true")
            self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def me(self):
        auth = self.headers.get("Authorization", "")
        return read_jwt(auth[7:]) if auth.startswith("Bearer ") else None

    def raw_body(self) -> str:
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n).decode() if n else ""

    def do_OPTIONS(self):  # noqa: N802
        self.send(204, b"", "text/plain")

    def do_GET(self):  # noqa: N802
        u = urlparse(self.path)
        p, q = u.path, parse_qs(u.query)
        if p == "/":
            return self.send(200, LOGIN, "text/html; charset=utf-8")
        if p == "/app":
            return self.send(200, APP, "text/html; charset=utf-8")
        if p == "/static/app.js":
            return self.send(200, APP_JS, "application/javascript")
        if p == "/static/app.js.map":  # seeded: source map with original source served in production
            return self.send(200, {"version": 3, "file": "app.js", "sources": ["src/main.js"],
                                   "sourcesContent": [ORIGINAL_JS], "names": [], "mappings": "AAAA"})
        if p == "/static/app.css":
            return self.send(200, APP_CSS, "text/css")
        if p == "/.env":  # seeded
            return self.send(200, f"NODE_ENV=production\nDB_HOST=db.internal\nDB_PASSWORD={DB_PASSWORD}\n"
                                  f"JWT_SECRET={JWT_SECRET}\nINTERNAL_KEY={INTERNAL_KEY}\n", "text/plain")
        if p == "/.git/HEAD":  # seeded
            return self.send(200, "ref: refs/heads/main\n", "text/plain")
        if p == "/.git/config":
            return self.send(200, "[core]\n\trepositoryformatversion = 0\n[remote \"origin\"]\n"
                                  "\turl = git@git.internal:notes/leaky-notes.git\n", "text/plain")
        if p == "/actuator/env":  # seeded: debug endpoint left on
            return self.send(200, {"activeProfiles": ["prod"], "propertySources": [
                {"name": "env", "properties": {"JWT_SECRET": JWT_SECRET, "DB_PASSWORD": DB_PASSWORD}}]})
        if p == "/favicon.ico":
            return self.send(204, b"", "image/x-icon")
        if not p.startswith("/api/"):
            return self.send(404, "<h1>Not found</h1>", "text/html; charset=utf-8")

        user = self.me()
        if not user:
            return self.send(401, {"error": "Sign in first"})
        if p == "/api/me":  # seeded: hash and reset token returned; no Cache-Control
            return self.send(200, public(user, full=True))
        if p == "/api/team":  # seeded: members get e-mail and phone of the whole org
            return self.send(200, [public(x) for x in USERS.values() if x["org"] == user["org"]])
        if p.startswith("/api/users/"):  # seeded: any user by id, across organisations
            try:
                other = USERS.get(int(p.rsplit("/", 1)[1]))
            except ValueError:
                other = None
            return self.send(200, public(other)) if other else self.send(404, {"error": "Not found"})
        if p == "/api/notes":
            return self.send(200, [n for n in NOTES if n["org"] == user["org"]],
                             extra={"Cache-Control": "no-store"})
        if p == "/api/search":
            term = (q.get("q") or [""])[0]
            if "'" in term:  # seeded: database error text returned to the client
                return self.send(500, "sqlite3.OperationalError: near \"" + term.split("'")[1][:20] +
                                 "\": syntax error\nQuery: SELECT id, title FROM notes WHERE org = 'acme' AND title LIKE '%"
                                 + term + "%'\n  File \"/srv/leaky-notes/app/search.py\", line 41, in search", "text/plain")
            hits = [n for n in NOTES if n["org"] == user["org"] and term.lower() in n["title"].lower()]
            return self.send(200, hits, extra={"Cache-Control": "no-store"})
        return self.send(404, {"error": "Not found"})

    def do_POST(self):  # noqa: N802
        p = urlparse(self.path).path
        raw = self.raw_body()
        if p == "/api/login":
            try:
                data = json.loads(raw or "{}")
            except json.JSONDecodeError:
                return self.send(400, {"error": "Bad request"})
            u = next((x for x in USERS.values() if x["email"] == data.get("email")), None)
            if not u or u["pw"] != data.get("password"):
                self.log("WARN", "failed sign-in")
                return self.send(401, {"error": "Wrong e-mail or password"})
            return self.send(200, {"token": make_jwt(u)})
        user = self.me()
        if not user:
            return self.send(401, {"error": "Sign in first"})
        if p == "/api/logout":  # seeded: nothing is revoked
            LOGGED_OUT.add(self.headers.get("Authorization", ""))
            return self.send(200, {"ok": True})
        if p == "/api/notes":
            try:
                data = json.loads(raw)
            except Exception as e:  # seeded: stack trace in the response (a fake path, not this file's)
                return self.send(500, "Traceback (most recent call last):\n"
                                      '  File "/srv/leaky-notes/app/notes.py", line 58, in create_note\n'
                                      "    data = json.loads(request.body)\n"
                                      f"json.decoder.JSONDecodeError: {e}\n", "text/plain")
            title = str(data.get("title", "")).strip()
            if not title:
                return self.send(400, {"error": "Title is required"})
            n = {"id": len(NOTES) + 1, "org": user["org"], "owner": user["id"], "title": title[:80],
                 "body": str(data.get("body", ""))[:500]}
            NOTES.append(n)
            self.log("INFO", f"note {n['id']} created by {user['id']}")
            return self.send(201, n)
        return self.send(404, {"error": "Not found"})

    def do_PATCH(self):  # noqa: N802
        p = urlparse(self.path).path
        user = self.me()
        if not user:
            return self.send(401, {"error": "Sign in first"})
        if p == "/api/me":
            try:
                data = json.loads(self.raw_body() or "{}")
            except json.JSONDecodeError:
                return self.send(400, {"error": "Bad request"})
            for k, v in data.items():  # seeded: mass assignment (role, org, email...)
                if k in user and k not in ("id", "password_hash", "reset_token", "pw"):
                    user[k] = v
            self.log("INFO", f"profile {user['id']} updated: {sorted(data)}")
            return self.send(200, public(user))
        return self.send(404, {"error": "Not found"})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8790)
    a = ap.parse_args()
    print(f"Leaky Notes on http://127.0.0.1:{a.port}/", flush=True)
    ThreadingHTTPServer(("127.0.0.1", a.port), H).serve_forever()


if __name__ == "__main__":
    main()
