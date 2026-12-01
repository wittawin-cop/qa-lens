#!/usr/bin/env python3
"""Sign in every test role and keep one browser session per role.

    auth.py --root <root>                              every role in the config
    auth.py --root <root> --role admin --manual        the USER signs in as admin by hand
    auth.py --root <root> --role approver --manual --login-url http://localhost:3000/login --rank 2
                                                       add a role that is not in the config yet
    auth.py --root <root> --check                      which sessions still work (opens each one)

Ways to get a role in, best first:
  1. manual   The user signs in in a visible browser (password, SSO, OTP, captcha). No
              value passes through the agent or the chat. Sign-in is detected and the
              window closes by itself. Sessions last until the app expires them.
  2. .env.qa  Steps in the config with ${NAME} values from <root>/.env.qa (git-ignored).
              Unattended, re-runnable (CI, long runs where sessions expire).
  3. anonymous  {"anonymous": true}: no session.

Roles come from qa-lens.config.json "roles":
  "roles": {
    "admin": {"rank": 3, "login_url": "http://localhost:3000/login",
              "steps": [{"action": "fill", "selector": "#email", "value": "${QA_ADMIN_EMAIL}"},
                        {"action": "fill", "selector": "#password", "value": "${QA_ADMIN_PASS}"},
                        {"action": "click", "selector": "button[type=submit]", "mutates": false}],
              "logged_in": {"url_contains": "/dashboard"}},
    "approver": {"rank": 2, "login_url": "...", "manual": true},
    "guest": {"rank": 0, "anonymous": true}
  }
A role with steps whose ${NAME} values are missing falls back to manual sign-in.
Sessions: qa-lens/.auth/<role>.json, used by capture.py, probe.py and apitest.py (--role).
Sign-in only runs against local/test hosts or allowed_hosts. Values are never printed.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture import (expand_env, host_allowed, launch, manual_sign_in, run_step,  # noqa: E402
                     save_session, signed_in)
from qa_lens import fail, load_config, load_env_qa, out, out_dir, resolve_root, role_state  # noqa: E402


def add_role(root: Path, cfg: dict, name: str, login_url: str, rank) -> dict:
    """Write a manual role into qa-lens.config.json (no secrets: the user signs in)."""
    role = {"login_url": login_url, "manual": True}
    if rank is not None:
        role["rank"] = rank
    cfg.setdefault("roles", {})[name] = role
    (root / "qa-lens.config.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return role


def check_session(pw, channel, r: dict, dest: Path, base_url: str) -> dict:
    """Reopen the page signing in led to (or the role's check_url) with the saved session:
    it works when no sign-in form is asked for there."""
    if not dest.exists():
        return {"ok": False, "error": "no saved session"}
    age_h = round((dt.datetime.now().timestamp() - dest.stat().st_mtime) / 3600, 1)
    landing = dest.with_suffix(".landing")
    url = r.get("check_url") or (landing.read_text(encoding="utf-8") if landing.exists() else base_url)
    browser = launch(pw, channel, headed=False)
    ctx = browser.new_context(storage_state=str(dest))
    page = ctx.new_page()
    try:
        page.goto(url, timeout=30000)
        page.wait_for_timeout(1500)
        ok = signed_in(page, r.get("login_url") or "", r.get("logged_in") or {}, need_left=False)
    except Exception as e:
        return {"ok": False, "error": str(e).splitlines()[0][:160], "age_hours": age_h}
    finally:
        browser.close()
    return {"ok": ok, "age_hours": age_h, **({} if ok else {"error": "session expired: sign in again"})}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--root")
    p.add_argument("--role", action="append", help="only these roles (repeatable)")
    p.add_argument("--manual", action="store_true", help="the user signs in by hand in a visible browser")
    p.add_argument("--login-url", help="with --manual: add the --role to the config with this login page")
    p.add_argument("--rank", type=int, help="with --login-url: higher = more power")
    p.add_argument("--check", action="store_true", help="open each saved session and report whether it still works")
    p.add_argument("--timeout", type=int, default=600, help="seconds to wait for a manual sign-in")
    p.add_argument("--channel")
    a = p.parse_args()

    root, _ = resolve_root(a.root)
    cfg = load_config(root)
    roles = cfg.get("roles") or {}
    allowed = cfg.get("allowed_hosts", [])
    if a.login_url:
        if not (a.manual and a.role and len(a.role) == 1):
            fail("--login-url adds one role: use it with --manual and a single --role.")
        if not host_allowed(a.login_url, allowed):
            fail(f"{a.login_url} is not a local/test/allowed host.")
        roles[a.role[0]] = add_role(root, cfg, a.role[0], a.login_url, a.rank)
    if not roles:
        fail("No 'roles' in qa-lens.config.json. Ask the user which roles exist and sign each in with "
             "auth.py --manual --role <name> --login-url <url> --rank <n>, or add entries with steps "
             "and put passwords in <root>/.env.qa (see config.example.json).")
    wanted = a.role or list(roles)
    unknown = [r for r in wanted if r not in roles]
    if unknown:
        fail(f"Unknown role(s) {unknown}; add one with --manual --login-url <url>.", known=list(roles))
    os.environ.update({k: v for k, v in load_env_qa(root).items() if k not in os.environ})
    (out_dir(root, cfg) / ".auth").mkdir(parents=True, exist_ok=True)
    (out_dir(root, cfg) / ".auth" / ".gitignore").write_text("*\n", encoding="utf-8")
    channel = a.channel or cfg.get("browser_channel", "msedge")

    from playwright.sync_api import Error as PWError, sync_playwright
    results = {}
    with sync_playwright() as pw:
        for name in wanted:
            r = roles[name]
            dest = role_state(root, name, cfg)
            if r.get("anonymous"):
                results[name] = {"ok": True, "anonymous": True}
                continue
            if a.check:
                results[name] = check_session(pw, channel, r, dest, cfg.get("base_url", ""))
                continue
            url = r.get("login_url") or cfg.get("base_url")
            if not url or not host_allowed(url, allowed):
                results[name] = {"ok": False, "error": f"login_url {url!r} is not a local/test/allowed host"}
                continue
            missing: set = set()
            steps = expand_env(r.get("steps", []), missing)
            manual = a.manual or r.get("manual") or not steps or bool(missing)
            if manual:
                label = f"{name}" + (f" (rank {r['rank']})" if "rank" in r else "")
                res = manual_sign_in(pw, channel, url, dest, label, r.get("logged_in"), a.timeout)
                if missing and not a.manual:
                    res["note"] = f"{sorted(missing)} not in .env.qa: asked the user to sign in instead"
                results[name] = res
                continue
            browser = launch(pw, channel, headed=False)
            page = browser.new_context(viewport={"width": 1280, "height": 900}).new_page()
            try:
                page.goto(url, timeout=30000)
                for s in steps:
                    run_step(page, s)
                # apps that sign in with fetch() navigate a moment later: poll, don't check once
                check = r.get("logged_in") or {}
                for _ in range(20):
                    page.wait_for_timeout(500)
                    if signed_in(page, url, check):
                        break
                else:
                    raise RuntimeError(f"still at {page.url} after 10 s; sign-in not detected "
                                       f"(logged_in check: {check or 'left the login page'})")
                page.wait_for_load_state("networkidle", timeout=10000)
                save_session(page.context, dest, page.url)
                results[name] = {"ok": True, "session": str(dest)}
            except (PWError, RuntimeError) as e:
                shot = out_dir(root, cfg) / "_rejected" / f"login-{name}.png"
                shot.parent.mkdir(parents=True, exist_ok=True)
                try:
                    page.screenshot(path=str(shot))
                except PWError:
                    shot = None
                results[name] = {"ok": False, "error": str(e).splitlines()[0][:200],
                                 "screenshot": str(shot) if shot else None}
            finally:
                browser.close()

    ok = all(v["ok"] for v in results.values())
    out({"ok": ok, "roles": results,
         "next": "Use --role <name> with capture.py, probe.py and apitest.py." if ok else
                 "For each failing role: auth.py --role <name> --manual (the user signs in), "
                 "or fix its selectors / .env.qa values."})


if __name__ == "__main__":
    main()
