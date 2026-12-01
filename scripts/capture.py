#!/usr/bin/env python3
"""Replay steps in a real browser, draw qa-lens annotations, save images/<ID>.png.

Modes
  --id U1 --spec cap.json            replay + annotate + save; the spec is kept in specs/U1.json
  --id U1                            recapture / retest from the saved specs/U1.json
  --id U1 --image shot.png --spec s  annotate an existing screenshot (rect = image pixels)
  --login https://host/login         open a visible browser, the USER signs in, session saved
                                     to qa-lens/.auth/state.json (prefer auth.py --manual --role R)

Spec "mask": ["css", ...] covers those elements (tokens, ID numbers, other people's data)
with a dark box; password fields are always covered.

Safety
  * goto targets AND every page reached after a step must be localhost/*.localhost/*.test,
    file://, or a host in qa-lens.config.json allowed_hosts.
  * Clicks that look like they change data (submit, save, book, delete, pay, send, ...)
    are refused unless the step says "mutates": false, or --allow-mutation is given.
    A replay repeats every step, so one approved click would otherwise repeat forever.
  * A capture that fails never overwrites the existing images/<ID>.png; it goes to _rejected/.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from qa_lens import current_mode, fail, load_config, load_store, out, out_dir, resolve_root, role_state  # noqa: E402

ANNOTATE_JS = (Path(__file__).resolve().parent / "annotate.js").read_text(encoding="utf-8")
ENV_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "[::1]"}
RISKY = re.compile(
    r"submit|save|book|confirm|delete|remove|pay|checkout|purchase|send|publish|post|order|"
    r"ยืนยัน|บันทึก|ส่ง|ลบ|ชำระ|จอง|สั่งซื้อ|โพสต์|เผยแพร่", re.I)
NOISE = re.compile(r"favicon|\.map(\?|$)|hot-update", re.I)


def expand_env(value, missing: set):
    if isinstance(value, str):
        def sub(m):
            v = os.environ.get(m.group(1))
            if v is None:
                missing.add(m.group(1))
                return ""
            return v
        return ENV_RE.sub(sub, value)
    if isinstance(value, list):
        return [expand_env(v, missing) for v in value]
    if isinstance(value, dict):
        return {k: expand_env(v, missing) for k, v in value.items()}
    return value


def host_allowed(url: str, allowed: list[str]) -> bool:
    u = urlparse(url)
    if u.scheme in ("file", "about", "data", "blob"):
        return True
    h = (u.hostname or "").lower()
    return (h in LOCAL_HOSTS or h.endswith(".localhost") or h.endswith(".test")
            or h in {a.lower() for a in allowed})


def parse_viewport(v: str) -> dict:
    w, h = (int(x) for x in v.lower().split("x"))
    return {"width": w, "height": h}


def is_mutating(step: dict) -> bool:
    if "mutates" in step:
        return bool(step["mutates"])
    if step.get("action") == "click":
        return bool(RISKY.search(step.get("selector", "")))
    if step.get("action") == "press" and step.get("key", "").lower() == "enter":
        return True
    return False


def run_step(page, s: dict) -> None:
    act = s["action"]
    t = s.get("timeout", 15000)
    if act == "goto":
        try:
            page.goto(s["url"], wait_until=s.get("wait_until", "load"), timeout=max(t, 30000))
        except Exception as e:
            # a 404/500 with no HTML body is exactly what a bug may want to show
            if "ERR_HTTP_RESPONSE_CODE_FAILURE" not in str(e):
                raise
    elif act == "click":
        page.click(s["selector"], timeout=t)
    elif act == "fill":
        page.fill(s["selector"], s.get("value", ""), timeout=t)
    elif act == "select":
        page.select_option(s["selector"], s.get("value"), timeout=t)
    elif act == "press":
        page.press(s.get("selector", "body"), s["key"], timeout=t)
    elif act == "hover":
        page.hover(s["selector"], timeout=t)
    elif act == "upload":  # set a file input: {"selector": "input[type=file]", "path": "C:/x.jpg"}
        page.set_input_files(s["selector"], s["path"], timeout=t)
    elif act == "scroll":
        page.mouse.wheel(0, s.get("dy", 600))
    elif act == "wait":
        page.wait_for_timeout(s.get("ms", 500))
    elif act == "wait_for":
        page.wait_for_selector(s["selector"], timeout=t)
    elif act == "eval":
        page.evaluate(s["script"])
    else:
        fail(f"Unknown step action {act!r}", allowed=["goto", "click", "fill", "select", "press",
                                                      "hover", "scroll", "upload", "wait", "wait_for", "eval"])


def launch(pw, channel: str, headed: bool):
    from playwright.sync_api import Error as PWError
    args = {"headless": not headed}
    if channel != "chromium":
        args["channel"] = channel
    try:
        return pw.chromium.launch(**args)
    except PWError as e:
        fail(f"Could not launch browser channel {channel!r}. Try --channel chrome, or "
             "`python -m playwright install chromium` then --channel chromium.", detail=str(e)[:300])


# ---------------------------------------------------------------- sign-in by the user

BANNER_JS = """(t) => { const add = () => { if (document.getElementById('qa-lens-banner') || !document.body) return;
  const d = document.createElement('div'); d.id = 'qa-lens-banner'; d.textContent = t;
  d.style.cssText = 'position:fixed;top:0;left:0;right:0;z-index:2147483647;background:#1F4E79;color:#fff;' +
    'font:600 14px system-ui,sans-serif;padding:6px 12px;text-align:center;pointer-events:none';
  document.body.appendChild(d); };
  document.readyState === 'loading' ? document.addEventListener('DOMContentLoaded', add) : add(); }"""


def login_form_visible(page) -> bool:
    try:
        return page.locator("input[type=password]:visible, input[autocomplete=one-time-code]:visible, "
                            "input[name*=otp i]:visible, input[id*=otp i]:visible").count() > 0
    except Exception:
        return True


def signed_in(page, login_url: str, check: dict, need_left: bool = True) -> bool:
    """The configured check, else: no password field visible and (unless need_left is
    False) the browser has left the login page."""
    try:
        if check.get("url_contains"):
            return check["url_contains"] in page.url
        if check.get("selector"):
            return page.locator(check["selector"]).first.is_visible()
    except Exception:
        return False
    left = urlparse(page.url).path.rstrip("/") != urlparse(login_url).path.rstrip("/")
    return (left or not need_left) and not login_form_visible(page)


def manual_sign_in(pw, channel: str, login_url: str, dest: Path, label: str,
                   check: dict | None = None, timeout_s: int = 600) -> dict:
    """Open a visible browser; the USER signs in (password, SSO, OTP, captcha). Nothing is
    typed by the script and no value is read. The session is saved as soon as sign-in is
    detected (or when the user closes the tab)."""
    import time
    browser = launch(pw, channel, headed=True)
    ctx = browser.new_context(viewport=None)
    banner = f"qa-lens: please sign in as {label}. This window closes by itself when you are in."
    ctx.add_init_script(f"({BANNER_JS})({json.dumps(banner)})")
    page = ctx.new_page()
    page.goto(login_url, timeout=30000)
    closed, ok_for, saw_form = False, 0, False
    end = time.time() + timeout_s
    while time.time() < end:
        if page.is_closed():
            closed = True
            break
        saw_form = saw_form or login_form_visible(page)
        # an app that signs in on the same URL (SPA at /) counts once its form went away
        ok_for = ok_for + 1 if signed_in(page, login_url, check or {}, need_left=not saw_form) else 0
        if ok_for >= 2:  # stable for 2 s: redirects after sign-in are done
            break
        page.wait_for_timeout(1000)
    else:
        browser.close()
        return {"ok": False, "error": f"no sign-in detected within {timeout_s}s"}
    landing = None if closed else page.url
    save_session(ctx, dest, landing)
    browser.close()
    return {"ok": True, "session": str(dest), "detected": not closed}


def save_session(ctx, dest: Path, landing: str | None) -> None:
    """Save the session, and the page signing in led to: auth.py --check reopens that page."""
    ctx.storage_state(path=str(dest))
    if landing:
        dest.with_suffix(".landing").write_text(landing, encoding="utf-8")


def do_login(a, root: Path, cfg: dict) -> None:
    if not host_allowed(a.login, cfg.get("allowed_hosts", [])):
        fail(f"Host of {a.login} is not allowed; add it to allowed_hosts after asking the user.")
    from playwright.sync_api import sync_playwright
    auth = out_dir(root, cfg) / ".auth"
    auth.mkdir(parents=True, exist_ok=True)
    (auth / ".gitignore").write_text("*\n", encoding="utf-8")
    with sync_playwright() as pw:
        res = manual_sign_in(pw, a.channel or cfg.get("browser_channel", "msedge"), a.login,
                             role_state(root, a.role, cfg), a.role or "your test account",
                             timeout_s=a.login_timeout)
    out({**res, "note": "Prefer auth.py --manual --role <name>: one saved session per role."})


# ---------------------------------------------------------------- capture

def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--root")
    p.add_argument("--id", help="bug code, e.g. U1 (becomes the file name)")
    p.add_argument("--spec", help="capture JSON file (omit to reuse specs/<ID>.json)")
    p.add_argument("--image", help="annotate this existing screenshot instead of replaying")
    p.add_argument("--login", metavar="URL", help="sign-in mode: the user logs in by hand")
    p.add_argument("--login-timeout", type=int, default=600, help="seconds to wait in --login")
    p.add_argument("--channel", help="msedge | chrome | chromium (default: config or msedge)")
    p.add_argument("--headed", action="store_true")
    p.add_argument("--role", help="use this role's session from auth.py (or \"role\" in the spec)")
    p.add_argument("--allow-mutation", action="store_true",
                   help="allow steps that change data (only after the user approved them in chat)")
    a = p.parse_args()

    root, _ = resolve_root(a.root)
    cfg = load_config(root)
    if a.login:
        return do_login(a, root, cfg)
    if not a.id:
        fail("--id is required (or use --login).")

    store = load_store(root)
    if not any(b["id"] == a.id for b in store["bugs"]):
        fail(f"Bug {a.id} is not in qa-lens.json; add it first so the codes stay in sync.")
    od = out_dir(root, cfg)
    saved_spec = od / "specs" / f"{a.id}.json"
    spec_path = Path(a.spec) if a.spec else saved_spec
    if not spec_path.exists():
        fail(f"No spec given and {saved_spec} does not exist.")
    raw_spec = json.loads(spec_path.read_text(encoding="utf-8"))
    spec = dict(raw_spec)
    for ann in spec.get("annotations", []):  # the primary box is this bug: label it with --id
        if ann.get("primary", True) and not ann.get("code"):
            ann["code"] = a.id
    allowed = cfg.get("allowed_hosts", [])

    if a.image:
        img = Path(a.image).resolve()
        if not img.exists():
            fail(f"Image {img} not found.")
        from PIL import Image
        with Image.open(img) as im:
            w, h = im.size
        page_html = od / ".work" / f"annotate-{a.id}.html"
        page_html.parent.mkdir(parents=True, exist_ok=True)
        page_html.write_text(
            f'<!doctype html><html><body style="margin:0"><img src="{img.as_uri()}" '
            f'style="display:block;width:{w}px;height:{h}px"></body></html>', encoding="utf-8")
        spec.update({"viewport": f"{w}x{h}", "full_page": False,
                     "steps": [{"action": "goto", "url": page_html.as_uri()}]})
        for ann in spec.get("annotations", []):
            if "rect" not in ann:
                fail("In --image mode every annotation needs rect:[x,y,w,h] in image pixels.")

    steps = list(spec.get("steps", []))
    if spec.get("login"):
        steps = list(cfg.get("login_steps", [])) + steps
    if spec.get("url") and not any(s.get("action") == "goto" for s in steps):
        steps.insert(0, {"action": "goto", "url": spec["url"]})

    for s in steps:
        if s.get("action") == "goto" and not host_allowed(s["url"], allowed):
            fail(f"Host of {s['url']} is not localhost/*.test or in allowed_hosts; "
                 "ask the user before testing it and add it to qa-lens.config.json.")
    risky = [s for s in steps if is_mutating(s)]
    mode = current_mode(root, cfg)
    # sandbox (local) and approved staging runs may change QA- test data; elsewhere ask first
    if risky and not (a.allow_mutation or mode["may_change_data"]):
        fail(f"Spec contains steps that may change data and this run is {mode['mode']}. Ask the user; "
             "if they approve, rerun with --allow-mutation, or mark harmless steps \"mutates\": false.",
             steps=[{k: v for k, v in s.items() if k in ("action", "selector", "key")} for s in risky])

    missing_env: set = set()
    steps = expand_env(steps, missing_env)
    if missing_env:
        fail("Missing environment variables (ask the user to set them; never write values to files).",
             variables=sorted(missing_env))

    from playwright.sync_api import Error as PWError, sync_playwright

    images = od / "images"
    rejected = od / "_rejected"
    deck_dir = od / ".deck"
    for d in (images, rejected, deck_dir):
        d.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    tmp = rejected / f".tmp-{a.id}-{stamp}.png"
    console, failed = [], []
    channel = a.channel or cfg.get("browser_channel", "msedge")
    role = a.role or spec.get("role")
    auth_state = role_state(root, role, cfg)
    if role and not auth_state.exists() and not (cfg.get("roles", {}).get(role, {}).get("anonymous")):
        fail(f"No session for role {role!r}; run auth.py --role {role} first.")

    with sync_playwright() as pw:
        browser = launch(pw, channel, a.headed)
        vp = parse_viewport(spec.get("viewport", "1440x900"))
        ctx_args = {"viewport": vp, "color_scheme": spec.get("color_scheme", "light"),
                    "locale": spec.get("locale", "th-TH"), "device_scale_factor": spec.get("scale", 1)}
        if vp["width"] < 768 and not a.image:
            ctx_args.update({"is_mobile": True, "has_touch": True})
        if auth_state.exists() and spec.get("auth", True) and not a.image:
            ctx_args["storage_state"] = str(auth_state)
        ctx = browser.new_context(**ctx_args)
        page = ctx.new_page()
        page.on("console", lambda m: m.type == "error" and console.append(m.text[:300]))
        page.on("pageerror", lambda e: console.append(f"pageerror: {str(e)[:300]}"))
        page.on("requestfailed", lambda r: not NOISE.search(r.url)
                and failed.append(f"{r.method} {r.url} ({r.failure})"))
        page.on("response", lambda r: r.status >= 400 and not NOISE.search(r.url)
                and failed.append(f"{r.status} {r.request.method} {r.url}"))

        done = 0
        try:
            for s in steps:
                run_step(page, s)
                done += 1
                if not host_allowed(page.url, allowed):
                    browser.close()
                    fail(f"Step {done} navigated to {page.url}, which is not an allowed host. Stopped.")
        except PWError as e:
            dbg = rejected / f"{a.id}-{stamp}-step{done + 1}.png"
            page.screenshot(path=str(dbg))
            browser.close()
            fail(f"Step {done + 1} failed: {steps[done]['action']} "
                 f"{steps[done].get('selector', steps[done].get('url', ''))}",
                 detail=str(e).splitlines()[0][:300], debug_screenshot=str(dbg),
                 kept=str(images / f"{a.id}.png") if (images / f"{a.id}.png").exists() else None)

        anns = spec.get("annotations", [])
        primary = next((x for x in anns if x.get("primary", True) and x.get("selector")), None)
        if primary and not spec.get("full_page"):
            try:
                page.locator(primary["selector"]).first.scroll_into_view_if_needed(timeout=3000)
            except PWError:
                pass
        full = bool(spec.get("full_page"))
        page.evaluate(ANNOTATE_JS)
        result = page.evaluate("([items, opts]) => window.__qaLensAnnotate(items, opts)",
                               [anns, {"fullPage": full}])
        page.wait_for_timeout(150)
        # tokens, ID numbers, other people's data: covered in the image, never shown
        shade = {"mask": [page.locator(sel) for sel in ["input[type=password]"] + spec.get("mask", [])],
                 "mask_color": "#263238"}
        page.screenshot(path=str(tmp), full_page=full, **shade)

        # Deck crop: a tall full-page image is unreadable on a slide, so keep a
        # viewport-sized crop centred on the primary box and its callout.
        crop = None
        page_h = page.evaluate("Math.max(document.documentElement.scrollHeight, innerHeight)")
        prim = next((d for d in result["drawn"] if d.get("primary")), None)
        if full and prim and page_h > vp["height"] * 1.2:
            b, c = prim["box"], prim.get("callout") or prim["box"]
            x0, y0 = min(b["x"], c["x"]), min(b["y"], c["y"])
            y1 = max(b["y"] + b["h"], c["y"] + c["h"])
            cy = (y0 + y1) / 2
            top = max(0, min(cy - vp["height"] / 2, page_h - vp["height"]))
            crop = rejected / f".tmp-{a.id}-{stamp}-deck.png"
            page.screenshot(path=str(crop), full_page=True, **shade,
                            clip={"x": 0, "y": top, "width": vp["width"], "height": vp["height"]})
        final_url = page.url
        browser.close()

    problems = result.get("layout_problems", [])
    ok = not result["missing"] and not problems
    dest = images / f"{a.id}.png"
    deck_img = deck_dir / f"{a.id}.png"
    if ok:
        shutil.move(str(tmp), dest)
        if crop:
            shutil.move(str(crop), deck_img)
        elif deck_img.exists():
            deck_img.unlink()
        if a.spec or not saved_spec.exists():
            saved_spec.parent.mkdir(parents=True, exist_ok=True)
            keep = dict(raw_spec)
            if a.image:
                keep["source_image"] = str(Path(a.image).resolve())
            saved_spec.write_text(json.dumps(keep, ensure_ascii=False, indent=2), encoding="utf-8")
        image_out = str(dest)
    else:
        rej = rejected / f"{a.id}-{stamp}.png"
        shutil.move(str(tmp), rej)
        if crop:
            Path(crop).unlink(missing_ok=True)
        image_out = str(rej)

    out({"ok": ok, "id": a.id, "image": image_out,
         "kept_previous_image": (not ok) and dest.exists(),
         "deck_crop": str(deck_img) if ok and crop else None,
         "final_url": final_url, "annotations_drawn": len(result["drawn"]),
         "selectors_not_found": result["missing"], "layout_problems": problems,
         "next": ("Rejected: fix the labels/selectors above and capture again." if not ok
                  else "Open the PNG and look at it before moving on."),
         "console_errors": console[:20], "failed_requests": failed[:20]})


if __name__ == "__main__":
    main()
