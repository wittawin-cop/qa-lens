#!/usr/bin/env python3
"""API-level testing: record what the app calls, replay it as other roles, probe IDs.

  record  apitest.py --root R record --role admin --url <page> [--spec flow.json] [--seconds 3]
          Opens the page signed in as the role, runs the steps, and saves every same-origin
          fetch/XHR (method, URL, body, status, response excerpt) to qa-lens/api/requests.json.
  send    apitest.py --root R send --role user --method POST --url <api> [--json '{...}'] [--repeat N]
          One request (or up to 3; 20 with --security) as a role; prints status, an excerpt
          and a curl line. Use it to confirm one rule at a time (validation, a role, a state).
  matrix  apitest.py --root R matrix [--roles admin,user,guest]
          Replays each recorded request as every other role and anonymously. A lower-ranked
          role (config "rank": higher = more power) or anonymous getting the same 2xx data is
          a candidate access-control bug.
  idor    apitest.py --root R idor [--role user]
          For recorded GETs with a numeric id, asks for id-1 and id+1 as the same role.
  leaks   apitest.py --root R leaks
          Sends nothing: scans recorded responses for fields that must not leave the server
          (password hashes, tokens, OTPs, ID numbers), other users' e-mail addresses, and
          stack traces / SQL / server paths in error bodies.

Data-changing requests (anything but GET/HEAD/OPTIONS) are sent only when the run may
change data (sandbox, or staging approved for this run). Hosts follow the allowlist.
Output: candidates in qa-lens/api/candidates-<time>.json, each with a curl repro where the
session is a placeholder (<COOKIE:role>, <TOKEN:role>), never the real value.
"""
from __future__ import annotations

import argparse
import datetime as dt
import difflib
import json
import os
import re
import shlex
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture import expand_env, host_allowed, is_mutating, launch, run_step  # noqa: E402
from qa_lens import (current_mode, fail, load_config, load_env_qa, out, out_dir,  # noqa: E402
                     resolve_root, role_state)

SAFE = {"GET", "HEAD", "OPTIONS"}
KEEP_HEADERS = {"content-type", "accept", "x-requested-with"}
ID_IN_PATH = re.compile(r"/(\d{1,12})(?=/|$)")
ID_IN_QUERY = re.compile(r"([?&](?:id|\w+_id|\w+Id)=)(\d{1,12})")


def api_dir(root, cfg) -> Path:
    d = out_dir(root, cfg) / "api"
    d.mkdir(parents=True, exist_ok=True)
    (d / ".gitignore").write_text("*\n", encoding="utf-8")  # holds tokens and private data
    return d


def load_requests(root, cfg) -> list[dict]:
    p = api_dir(root, cfg) / "requests.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def save_requests(root, cfg, reqs) -> None:
    (api_dir(root, cfg) / "requests.json").write_text(json.dumps(reqs, ensure_ascii=False, indent=1), encoding="utf-8")


def tokens(root, cfg) -> dict:
    p = api_dir(root, cfg) / "tokens.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def curl(method, url, body=None, ctype=None, role=None, bearer=False) -> str:
    parts = ["curl", "-i", "-X", method, shlex.quote(url)]
    if role:
        parts += ["-H", shlex.quote(f"Cookie: <COOKIE:{role}>")]
        if bearer:
            parts += ["-H", shlex.quote(f"Authorization: Bearer <TOKEN:{role}>")]
    if body is not None:
        parts += ["-H", shlex.quote(f"Content-Type: {ctype or 'application/json'}"), "--data", shlex.quote(body)]
    return " ".join(parts)


def gate(method, mode, allowed, url):
    if not host_allowed(url, allowed):
        fail(f"{url} is not a local/test/allowed host.")
    if method.upper() not in SAFE and not mode["may_change_data"]:
        fail(f"{method} changes data and this run is {mode['mode']} without approval. "
             "On staging ask the user once, then init --approve-staging.")


def request_ctx(pw, root, cfg, role):
    state = role_state(root, role, cfg) if role else None
    if state and not state.exists() and not (cfg.get("roles", {}).get(role, {}).get("anonymous")):
        fail(f"No session for role {role!r}; run auth.py --role {role} first.")
    kw = {"storage_state": str(state)} if state and state.exists() else {}
    return pw.request.new_context(ignore_https_errors=True, **kw)


def do(ctx, method, url, body=None, ctype=None, bearer=None):
    headers = {}
    if body is not None:
        headers["Content-Type"] = ctype or "application/json"
    if bearer:
        headers["Authorization"] = f"Bearer {bearer}"
    r = ctx.fetch(url, method=method, data=body, headers=headers, max_redirects=0, timeout=20000)
    text = ""
    try:
        text = r.text()
    except Exception:
        pass
    return r.status, text


def excerpt(text, n=300):
    return " ".join(text.split())[:n]


def _leaves(obj, out):
    if isinstance(obj, dict):
        for v in obj.values():
            _leaves(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _leaves(v, out)
    elif obj is not None:
        out.add(str(obj))
    return out


def similar(a, b) -> float:
    """How much of the same DATA two responses carry (not just the same shape).
    JSON: overlap of the values; otherwise text similarity."""
    if not a and not b:
        return 1.0
    try:
        va, vb = _leaves(json.loads(a), set()), _leaves(json.loads(b), set())
        if va or vb:
            return len(va & vb) / len(va | vb)
    except (ValueError, TypeError):
        pass
    return difflib.SequenceMatcher(None, a[:3000], b[:3000]).ratio()


def ledger(root, what, role, where):
    """Data-changing replays create records: list them in the report's test-data table."""
    from qa_lens import load_store, now, save_store
    data = load_store(root)
    data.setdefault("test_data", []).append({"run": data["runs"][-1]["id"] if data["runs"] else "",
                                             "date": now(), "what": what, "role": role, "where": where})
    save_store(root, data)


# ---------------------------------------------------------------- commands

def cmd_record(a, root, cfg, mode):
    from playwright.sync_api import sync_playwright
    allowed = cfg.get("allowed_hosts", [])
    gate("GET", mode, allowed, a.url)
    steps = []
    if a.spec:
        spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
        steps = spec.get("steps", [])
        if any(is_mutating(s) for s in steps) and not mode["may_change_data"]:
            fail("The flow changes data but this run may not; see init's mode.")
    os.environ.update({k: v for k, v in load_env_qa(root).items() if k not in os.environ})
    missing: set = set()
    steps = expand_env(steps, missing)
    if missing:
        fail("Missing variables", variables=sorted(missing))
    origin = urlparse(a.url).hostname
    reqs = load_requests(root, cfg)
    toks = tokens(root, cfg)
    seen = []
    with sync_playwright() as pw:
        browser = launch(pw, a.channel or cfg.get("browser_channel", "msedge"), headed=False)
        state = role_state(root, a.role, cfg) if a.role else None
        ctx = browser.new_context(**({"storage_state": str(state)} if state and state.exists() else {}))
        page = ctx.new_page()

        def on_response(resp):
            req = resp.request
            if req.resource_type not in ("xhr", "fetch") or urlparse(req.url).hostname != origin:
                return
            auth = req.headers.get("authorization", "")
            if auth.lower().startswith("bearer ") and a.role:
                toks[a.role] = auth[7:]
            try:
                text = resp.text()
            except Exception:
                text = ""
            seen.append({"role": a.role or "anonymous", "method": req.method, "url": req.url,
                         "body": req.post_data, "ctype": req.headers.get("content-type"),
                         "bearer": bool(auth), "status": resp.status, "response": text[:3000],
                         "recorded": dt.datetime.now().isoformat(timespec="seconds")})
        page.on("response", on_response)
        page.goto(a.url, wait_until="load", timeout=45000)
        for s in steps:
            run_step(page, s)
            if not host_allowed(page.url, allowed):
                fail(f"Navigated to {page.url}, not an allowed host. Stopped.")
        page.wait_for_timeout(int(a.seconds * 1000))
        browser.close()
    start = len(reqs)
    for i, r in enumerate(seen):
        r["rid"] = f"Q{start + i + 1:03d}"
    reqs += seen
    save_requests(root, cfg, reqs)
    if toks:
        (api_dir(root, cfg) / "tokens.json").write_text(json.dumps(toks), encoding="utf-8")
    out({"ok": True, "recorded": len(seen), "total": len(reqs),
         "requests": [f"{r['rid']} {r['status']} {r['method']} {urlparse(r['url']).path}" for r in seen][:40]})


def cmd_send(a, root, cfg, mode):
    from playwright.sync_api import sync_playwright
    gate(a.method, mode, cfg.get("allowed_hosts", []), a.url)
    body = a.json if a.json is not None else a.data
    # 3 shows a double submit or a missing limiter on a QA account; more only in security mode
    n = max(1, min(a.repeat, 20 if a.security else 3))
    statuses, last = [], ""
    with sync_playwright() as pw:
        ctx = request_ctx(pw, root, cfg, a.role)
        tok = tokens(root, cfg).get(a.role) if a.role else None
        for _ in range(n):
            st, last = do(ctx, a.method.upper(), a.url, body, a.ctype, tok)
            statuses.append(st)
        ctx.dispose()
    if a.method.upper() not in SAFE and any(200 <= s < 300 for s in statuses):
        ledger(root, f"send {a.method.upper()} {urlparse(a.url).path} ×{n} → {statuses[-1]}: {excerpt(last, 80)}",
               a.role or "anonymous", a.url)
    out({"ok": True, "statuses": statuses, "response_excerpt": excerpt(last, 500),
         "curl": curl(a.method.upper(), a.url, body, a.ctype, a.role, bool(tok)),
         "note": "Record any data this created with qa_lens.py data --what ..."
                 if a.method.upper() not in SAFE else ""})


def cmd_matrix(a, root, cfg, mode):
    from playwright.sync_api import sync_playwright
    roles_cfg = cfg.get("roles") or {}
    names = a.roles.split(",") if a.roles else list(roles_cfg)
    # a role without a session is reported, not fatal: the others still get compared
    no_session = [n for n in names if not roles_cfg.get(n, {}).get("anonymous")
                  and not role_state(root, n, cfg).exists()]
    names = [n for n in names if n not in no_session]
    rank = {n: roles_cfg.get(n, {}).get("rank") for n in names}
    reqs = [r for r in load_requests(root, cfg) if r["status"] < 400]
    # one probe per method + path shape
    uniq = {}
    for r in reqs:
        key = (r["method"], ID_IN_PATH.sub("/{id}", urlparse(r["url"]).path), r["role"])
        uniq.setdefault(key, r)
    toks = tokens(root, cfg)
    cands, skipped = [], 0
    allowed = cfg.get("allowed_hosts", [])
    with sync_playwright() as pw:
        ctxs = {n: request_ctx(pw, root, cfg, None if roles_cfg.get(n, {}).get("anonymous") else n) for n in names}
        ctxs.setdefault("anonymous", pw.request.new_context(ignore_https_errors=True))
        for r in uniq.values():
            if not host_allowed(r["url"], allowed):
                continue
            if r["method"] not in SAFE and not mode["may_change_data"]:
                skipped += 1
                continue
            for other, ctx in ctxs.items():
                if other == r["role"]:
                    continue
                tok = toks.get(other) if r.get("bearer") else None
                st, text = do(ctx, r["method"], r["url"], r.get("body"), r.get("ctype"), tok)
                if r["method"] not in SAFE and 200 <= st < 300:
                    ledger(root, f"matrix replay {r['method']} {urlparse(r['url']).path} as {other} → {st}",
                           other, r["url"])
                if not 200 <= st < 300:
                    continue
                sim = similar(r["response"], text)
                lower = other == "anonymous" or roles_cfg.get(other, {}).get("anonymous") or (
                    rank.get(other) is not None and rank.get(r["role"]) is not None and rank[other] < rank[r["role"]])
                if lower and sim >= 0.6:
                    conf = 8 if sim >= 0.9 else 6
                elif not lower and rank.get(other) is None and sim >= 0.9:
                    conf = 4  # no ranks configured: could be shared data, needs a look
                else:
                    continue
                cands.append({
                    "check": "authz", "severity": "High" if r["method"] not in SAFE else "Medium",
                    "confidence": conf, "category": "Security",
                    "title": f"{other} gets {st} on {r['method']} {urlparse(r['url']).path} recorded as {r['role']}",
                    "evidence": {"owner_status": r["status"], "other_status": st, "similarity": round(sim, 2),
                                 "owner_excerpt": excerpt(r["response"], 200), "other_excerpt": excerpt(text, 200)},
                    "oracle": "OWASP A01 Broken Access Control: a lower role must not use a higher role's endpoint/data",
                    "repro_curl": curl(r["method"], r["url"], r.get("body"), r.get("ctype"),
                                       None if other == "anonymous" else other, bool(tok)),
                    "how_to_confirm": "Check that the endpoint is meant to be private to the owner role and the data "
                                      "is really another role's; then look at the server-side authorization check."})
        for c in ctxs.values():
            c.dispose()
    save_candidates(root, cfg, "matrix", cands, extra={"replayed": len(uniq), "skipped_data_changing": skipped,
                                                      "roles_without_session (run auth.py)": no_session})


def cmd_idor(a, root, cfg, mode):
    from playwright.sync_api import sync_playwright
    reqs = [r for r in load_requests(root, cfg) if r["method"] == "GET" and r["status"] < 400
            and (not a.role or r["role"] == a.role)]
    toks = tokens(root, cfg)
    cands, tried = [], 0
    with sync_playwright() as pw:
        ctxs = {}
        for r in reqs:
            url = r["url"]
            m = ID_IN_PATH.search(urlparse(url).path) or ID_IN_QUERY.search(url)
            if not m:
                continue
            role = r["role"]
            ctx = ctxs.get(role) or ctxs.setdefault(role, request_ctx(pw, root, cfg, None if role == "anonymous" else role))
            num = int(m.group(m.lastindex))
            for other_id in (num - 1, num + 1):
                if other_id < 0:
                    continue
                if ID_IN_PATH.search(urlparse(url).path):
                    p = urlparse(url)
                    path = p.path[:m.start(1)] + str(other_id) + p.path[m.end(1):]
                    new = p._replace(path=path).geturl()
                else:
                    new = url[:m.start(2)] + str(other_id) + url[m.end(2):]
                tried += 1
                st, text = do(ctx, "GET", new, None, None, toks.get(role) if r.get("bearer") else None)
                if 200 <= st < 300 and text and similar(r["response"], text) < 0.98:
                    cands.append({
                        "check": "idor", "severity": "High", "confidence": 5, "category": "Security",
                        "title": f"{role} can read id {other_id} via {urlparse(new).path}",
                        "evidence": {"own_url": url, "other_url": new, "status": st, "excerpt": excerpt(text, 240)},
                        "oracle": "OWASP A01 (IDOR): a user reads only records they own or are allowed to see",
                        "repro_curl": curl("GET", new, role=None if role == "anonymous" else role,
                                           bearer=bool(r.get("bearer"))),
                        "how_to_confirm": "Is that record someone else's and not meant to be visible to this role "
                                          "(e.g. another company's booking)? Admin roles may legitimately see all."})
        for c in ctxs.values():
            c.dispose()
    save_candidates(root, cfg, "idor", cands, extra={"ids_tried": tried})


SENSITIVE_FIELD = re.compile(r"^(password|passwd|password_?hash|hash|salt|secret|.*_secret|otp|pin|"
                             r"reset_?token|refresh_?token|api_?key|private_?key|ssn|citizen_?id|national_?id|"
                             r"id_?card|card_?number|cvv|cvc)$", re.I)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
ERROR_LEAK = re.compile(r"Traceback \(most recent call last\)|at [\w$.]+\([\w.]+\.java:\d+\)|SQLSTATE|"
                        r"syntax error at or near|ORA-\d{5}|node_modules/|/home/\w+/|[A-Z]:\\\\?(Users|inetpub|app|src)\b|"
                        r"Exception in thread|stack\"\s*:\s*\"\w*Error", re.I)


def _keys(obj, out):
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.append(k)
            _keys(v, out)
    elif isinstance(obj, list):
        for v in obj[:50]:
            _keys(v, out)
    return out


def cmd_leaks(a, root, cfg, mode):
    """Read-only: look at what recorded responses already returned. Sends nothing."""
    cands = []
    for r in load_requests(root, cfg):
        path = urlparse(r["url"]).path
        text = r.get("response") or ""
        try:
            body = json.loads(text)
        except (ValueError, TypeError):
            body = None
        if body is not None:
            bad = sorted({k for k in _keys(body, []) if SENSITIVE_FIELD.match(str(k))})
            if bad:
                cands.append({
                    "check": "data-exposure", "severity": "High", "confidence": 7, "category": "Security",
                    "title": f"{r['method']} {path} returns {', '.join(bad[:4])}",
                    "evidence": {"rid": r["rid"], "role": r["role"], "fields": bad},
                    "oracle": "OWASP API3 Excessive Data Exposure: responses carry only what the client shows",
                    "repro_curl": curl(r["method"], r["url"], r.get("body"), r.get("ctype"),
                                       None if r["role"] == "anonymous" else r["role"], bool(r.get("bearer"))),
                    "how_to_confirm": "Look at the field values (do not copy them): real hashes/tokens/IDs?"})
            emails = set(EMAIL.findall(text))
            if len(emails) > 1:
                cands.append({
                    "check": "pii-exposure", "severity": "Medium", "confidence": 5, "category": "Security",
                    "title": f"{r['method']} {path} as {r['role']} returns {len(emails)} e-mail addresses",
                    "evidence": {"rid": r["rid"], "role": r["role"], "count": len(emails),
                                 "sample": [e[:3] + "…@" + e.split("@")[1] for e in list(emails)[:3]]},
                    "oracle": "PDPA / OWASP API3: a role sees only the personal data it needs",
                    "repro_curl": curl(r["method"], r["url"], r.get("body"), r.get("ctype"),
                                       None if r["role"] == "anonymous" else r["role"], bool(r.get("bearer"))),
                    "how_to_confirm": "Are these other users' addresses this role should not see?"})
        m = ERROR_LEAK.search(text)
        if m:
            cands.append({
                "check": "error-leak", "severity": "Medium", "confidence": 7, "category": "Security",
                "title": f"{r['method']} {path} leaks internals in its response ({r['status']})",
                "evidence": {"rid": r["rid"], "match": m.group(0)[:80]},
                "oracle": "OWASP A05: errors return a generic message; stack traces, SQL and paths stay in the server log",
                "repro_curl": curl(r["method"], r["url"], r.get("body"), r.get("ctype"),
                                   None if r["role"] == "anonymous" else r["role"], bool(r.get("bearer"))),
                "how_to_confirm": "Reproduce it; malformed input via send (bad JSON, wrong type, a quote) often triggers it."})
    # the same endpoint recorded as several roles is one finding; keep which roles saw it
    merged = {}
    for c in cands:
        e = c["evidence"]
        key = (c["check"], c["title"].split(" as ")[0].split(" returns ")[0], str(e.get("fields") or e.get("match", "")))
        if key in merged:
            merged[key]["evidence"].setdefault("also_roles", []).append(e.get("role"))
        else:
            merged[key] = c
    save_candidates(root, cfg, "leaks", list(merged.values()),
                    extra={"responses_scanned": len(load_requests(root, cfg))})


def save_candidates(root, cfg, kind, cands, extra):
    for i, c in enumerate(cands, 1):
        c["cid"] = f"{kind[:2].upper()}{i:02d}"
    p = api_dir(root, cfg) / f"candidates-{kind}-{dt.datetime.now():%Y%m%d-%H%M%S}.json"
    p.write_text(json.dumps(cands, ensure_ascii=False, indent=1), encoding="utf-8")
    out({"ok": True, "report": str(p), **extra, "candidates": [
        {k: c[k] for k in ("cid", "severity", "confidence", "title")} for c in cands],
        "next": "Confirm each (is the data really private? is the role really lower?) before qa_lens.py add; "
                "put the curl in the bug's repro_curl."})


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--root")
    p.add_argument("--channel")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("record"); s.add_argument("--role"); s.add_argument("--url", required=True)
    s.add_argument("--spec"); s.add_argument("--seconds", type=float, default=2.0)
    s = sub.add_parser("send"); s.add_argument("--role"); s.add_argument("--method", default="GET")
    s.add_argument("--url", required=True); s.add_argument("--json"); s.add_argument("--data")
    s.add_argument("--ctype"); s.add_argument("--repeat", type=int, default=1, help="max 3 (20 with --security)")
    s.add_argument("--security", action="store_true", help="security mode, only when the user asked for it")
    s = sub.add_parser("matrix"); s.add_argument("--roles")
    s = sub.add_parser("idor"); s.add_argument("--role")
    sub.add_parser("leaks")
    a = p.parse_args()
    root, _ = resolve_root(a.root)
    cfg = load_config(root)
    mode = current_mode(root, cfg)
    {"record": cmd_record, "send": cmd_send, "matrix": cmd_matrix, "idor": cmd_idor,
     "leaks": cmd_leaks}[a.cmd](a, root, cfg, mode)


if __name__ == "__main__":
    main()
