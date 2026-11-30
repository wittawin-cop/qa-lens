#!/usr/bin/env python3
"""Sign in every test role and keep one browser session per role.

    auth.py --root <root> [--role admin] [--manual] [--check]

Roles come from qa-lens.config.json "roles"; secrets come from <root>/.env.qa (git-ignored)
or the environment, referenced as ${NAME}. Sessions are saved to qa-lens/.auth/<role>.json
and used by capture.py, probe.py and apitest.py (pass --role there).

  "roles": {
    "admin": {"login_url": "http://localhost:3000/login",
              "steps": [{"action": "fill", "selector": "#email", "value": "${QA_ADMIN_EMAIL}"},
                        {"action": "fill", "selector": "#password", "value": "${QA_ADMIN_PASS}"},
                        {"action": "click", "selector": "button[type=submit]"}],
              "logged_in": {"url_contains": "/dashboard"}},
    "user":  {...},
    "guest": {"anonymous": true},
    "sso":   {"login_url": "...", "manual": true}
  }

Automatic sign-in only runs against local/test hosts or allowed_hosts. Values are never
printed. A role marked "manual" (or --manual) opens a visible browser for the user.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture import expand_env, host_allowed, launch, run_step  # noqa: E402
from qa_lens import fail, load_config, load_env_qa, out, out_dir, resolve_root, role_state  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--root")
    p.add_argument("--role", action="append", help="only these roles (repeatable)")
    p.add_argument("--manual", action="store_true", help="the user signs in by hand in a visible browser")
    p.add_argument("--check", action="store_true", help="only report which roles have a working session")
    p.add_argument("--channel")
    a = p.parse_args()

    root, _ = resolve_root(a.root)
    cfg = load_config(root)
    roles = cfg.get("roles") or {}
    if not roles:
        fail("No 'roles' in qa-lens.config.json. Add one entry per role (see config.example.json); "
             "put passwords in <root>/.env.qa, never in the config.")
    wanted = a.role or list(roles)
    unknown = [r for r in wanted if r not in roles]
    if unknown:
        fail(f"Unknown role(s) {unknown}", known=list(roles))
    os.environ.update({k: v for k, v in load_env_qa(root).items() if k not in os.environ})
    allowed = cfg.get("allowed_hosts", [])
    (out_dir(root, cfg) / ".auth").mkdir(parents=True, exist_ok=True)
    (out_dir(root, cfg) / ".auth" / ".gitignore").write_text("*\n", encoding="utf-8")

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
                results[name] = {"ok": dest.exists(), "session": str(dest) if dest.exists() else None}
                continue
            url = r.get("login_url") or cfg.get("base_url")
            if not url or not host_allowed(url, allowed):
                results[name] = {"ok": False, "error": f"login_url {url!r} is not a local/test/allowed host"}
                continue
            manual = a.manual or r.get("manual")
            missing: set = set()
            steps = expand_env(r.get("steps", []), missing)
            if not manual and missing:
                results[name] = {"ok": False, "error": "missing in .env.qa or environment",
                                 "variables": sorted(missing)}
                continue
            browser = launch(pw, a.channel or cfg.get("browser_channel", "msedge"), headed=bool(manual))
            ctx = browser.new_context(viewport=None if manual else {"width": 1280, "height": 900})
            page = ctx.new_page()
            try:
                page.goto(url, timeout=30000)
                if manual:
                    page.wait_for_event("close", timeout=600_000)  # the user signs in, then closes the tab
                else:
                    for s in steps:
                        run_step(page, s)
                    page.wait_for_load_state("networkidle", timeout=10000)
                    check = r.get("logged_in") or {}
                    if check.get("url_contains") and check["url_contains"] not in page.url:
                        raise RuntimeError(f"still at {page.url}; expected the URL to contain {check['url_contains']!r}")
                    if check.get("selector"):
                        page.wait_for_selector(check["selector"], timeout=8000)
                ctx.storage_state(path=str(dest))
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
                 "Fix the failing roles (selectors, .env.qa values) or ask the user to sign in with --manual."})


if __name__ == "__main__":
    main()
