#!/usr/bin/env python3
"""Automated sweep of pages × viewports. Produces CANDIDATE findings, not bugs.

Each candidate has a suggested category, severity and confidence, the evidence, the
"oracle" (why it would be a bug) and how to confirm it. Claude verifies a candidate
(and usually reproduces it) before logging it with qa_lens.py add.

Checks per page and viewport
  accessibility  axe-core 4.10 (WCAG 2.0/2.1/2.2 A+AA), tap targets < 24px on mobile
  performance    TTFB, FCP, LCP, CLS, longest interaction-blocking task, bytes by type
  stability      console errors, page errors, failed requests / HTTP 4xx-5xx
  layout         horizontal scroll, broken images
  content        title, meta description, viewport, lang, Open Graph tags, h1 count
  links          same-origin links answer < 400 (first viewport only; risky URLs skipped)
  security       response headers, cookie flags, secrets in same-origin JS (read-only)
  leaks          passive, from what the page loaded: source maps, tokens in Web Storage, JWT
                 claims, tokens/PII in URLs, caching of the page's own GET APIs.
                 --security (opt-in) adds exposed files (.env, .git, actuator, dumps, API
                 docs) and CORS with a foreign Origin (first viewport; files once per origin)

Read-only: it only loads pages (GET) and never clicks. Hosts follow the same allowlist
as capture.py.

  probe.py --root <root> --url http://localhost:5180/ --url http://localhost:5180/edit/?t=envelope
           [--viewports 1440x900,390x844] [--production-build] [--no-links]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path
from urllib.parse import urljoin, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture import NOISE, host_allowed, launch, parse_viewport  # noqa: E402
from qa_lens import fail, load_config, load_store, out, out_dir, resolve_root, role_state  # noqa: E402

AXE_JS = (Path(__file__).resolve().parent / "vendor" / "axe.min.js").read_text(encoding="utf-8")
LOCAL = re.compile(r"^(localhost|127\.0\.0\.1|\[?::1\]?|.*\.localhost|.*\.test)$", re.I)
# Links that act (sign out, start a login, delete...) are never requested.
RISKY_LINK = re.compile(r"logout|log-out|signout|sign-out|delete|remove|destroy|unsubscribe|"
                        r"cancel|reset|clear|purge|/admin|auth|login|signin|sign-in|oauth|callback|"
                        r"pay|checkout|confirm", re.I)
SECRET_PATTERNS = {
    "AWS access key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "Google API key": re.compile(r"AIza[0-9A-Za-z\-_]{35}"),
    "Stripe live secret key": re.compile(r"sk_live_[0-9a-zA-Z]{24,}"),
    "GitHub token": re.compile(r"gh[pousr]_[A-Za-z0-9]{36,}"),
    "Slack token": re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),
    "Private key": re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----"),
}

# Collected before any page script runs, so LCP/CLS observers see everything.
PERF_INIT = """
(() => {
  const s = window.__qaPerf = { lcp: 0, cls: 0, longTask: 0 };
  try { new PerformanceObserver(l => { for (const e of l.getEntries()) s.lcp = Math.max(s.lcp, e.startTime); })
        .observe({ type: 'largest-contentful-paint', buffered: true }); } catch (e) {}
  try { new PerformanceObserver(l => { for (const e of l.getEntries()) if (!e.hadRecentInput) s.cls += e.value; })
        .observe({ type: 'layout-shift', buffered: true }); } catch (e) {}
  try { new PerformanceObserver(l => { for (const e of l.getEntries()) s.longTask = Math.max(s.longTask, e.duration); })
        .observe({ type: 'longtask', buffered: true }); } catch (e) {}
})();
"""

PAGE_FACTS = """
([mobile, vpWidth]) => {
  const nav = performance.getEntriesByType('navigation')[0] || {};
  const paint = Object.fromEntries(performance.getEntriesByType('paint').map(p => [p.name, p.startTime]));
  const bytes = {}; let requests = 0;
  for (const r of performance.getEntriesByType('resource')) {
    requests++; const t = r.initiatorType === 'link' && /\\.css/.test(r.name) ? 'css' : r.initiatorType;
    bytes[t] = (bytes[t] || 0) + (r.transferSize || r.encodedBodySize || 0);
  }
  const sel = (el) => {
    if (el.id) return '#' + CSS.escape(el.id);
    const cls = [...el.classList].slice(0, 2).map(c => '.' + CSS.escape(c)).join('');
    return el.tagName.toLowerCase() + cls;
  };
  // Mobile emulation widens innerWidth to fit overflowing content, so compare with the
  // viewport we asked for, not with what the page reports.
  const vw = Math.min(vpWidth, document.documentElement.clientWidth);
  const overflow = document.documentElement.scrollWidth > vw + 1
    ? [...document.querySelectorAll('body *')].filter(e => { const r = e.getBoundingClientRect();
        return r.width > 0 && r.right > vw + 1 && getComputedStyle(e).position !== 'fixed'; })
        .slice(0, 5).map(e => sel(e) + ' right=' + Math.round(e.getBoundingClientRect().right))
    : [];
  const targets = [...document.querySelectorAll('a[href],button,input:not([type=hidden]),select,textarea,[role=button]')];
  const rects = targets.map(t => t.getBoundingClientRect());
  // WCAG 2.5.8 spacing exception: a 24px square centred on the target touches no other target
  const spaced = (e, r) => { const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    const sq = { l: cx - 12, t: cy - 12, r: cx + 12, b: cy + 12 };
    return targets.every((o, i) => o === e || o.contains(e) || e.contains(o) || !rects[i].width ||
      rects[i].right <= sq.l || rects[i].left >= sq.r || rects[i].bottom <= sq.t || rects[i].top >= sq.b); };
  const small = !mobile ? [] : targets
    .filter(e => { const r = e.getBoundingClientRect(); const cs = getComputedStyle(e);
      if (r.width > 0 && r.height > 0 && (r.width < 24 || r.height < 24) && spaced(e, r)) return false;
      if (!(r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && (r.width < 24 || r.height < 24))) return false;
      if (e.tagName === 'A' && cs.display === 'inline') return false;          // links in running text are exempt
      const wrap = e.closest('label, button, a[href], [role=button]');          // a bigger clickable wrapper counts
      if (wrap && wrap !== e) { const w = wrap.getBoundingClientRect(); if (w.width >= 24 && w.height >= 24) return false; }
      if (e.labels && [...e.labels].some(l => { const w = l.getBoundingClientRect(); return w.width >= 24 && w.height >= 24; })) return false;
      return true; })
    .slice(0, 8).map(e => { const r = e.getBoundingClientRect(); return sel(e) + ` ${Math.round(r.width)}x${Math.round(r.height)}`; });
  const brokenImages = [...document.images].filter(i => i.complete && i.naturalWidth === 0 && i.src)
    .slice(0, 8).map(i => i.currentSrc || i.src);
  const meta = (n) => document.querySelector(`meta[name="${n}"],meta[property="${n}"]`)?.content || '';
  const links = [...document.querySelectorAll('a[href]')].map(a => a.href);
  return {
    url: location.href, title: document.title, lang: document.documentElement.lang,
    description: meta('description'), viewport: meta('viewport'),
    og: { title: meta('og:title'), image: meta('og:image'), description: meta('og:description') },
    h1: document.querySelectorAll('h1').length,
    ttfb: nav.responseStart ? Math.round(nav.responseStart - nav.requestStart) : null,
    fcp: paint['first-contentful-paint'] ? Math.round(paint['first-contentful-paint']) : null,
    lcp: Math.round(window.__qaPerf?.lcp || 0), cls: +(window.__qaPerf?.cls || 0).toFixed(3),
    longTask: Math.round(window.__qaPerf?.longTask || 0),
    bytes, requests, overflow, small, brokenImages, links,
  };
}
"""

AXE_RUN = """
async () => {
  const r = await axe.run(document, {
    runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'] },
    resultTypes: ['violations'],
  });
  return r.violations.map(v => ({
    id: v.id, impact: v.impact, help: v.help, helpUrl: v.helpUrl,
    tags: v.tags.filter(t => /^wcag\\d/.test(t)),
    count: v.nodes.length,
    nodes: v.nodes.slice(0, 3).map(n => ({ target: n.target.join(' '), html: n.html.slice(0, 160),
                                           summary: (n.failureSummary || '').slice(0, 220) })),
  }));
}
"""


def cand(out_list, check, category, severity, confidence, page, viewport, title, evidence, oracle,
         confirm, selector=None):
    out_list.append({"check": check, "category": category, "severity": severity,
                     "confidence": confidence, "page": page, "viewport": viewport, "title": title,
                     "evidence": evidence, "oracle": oracle, "how_to_confirm": confirm,
                     **({"selector": selector} if selector else {})})


def probe_page(ctx, url, vp_name, mobile, first, cands, facts_out, a, allowed, dev):
    vp_width = parse_viewport(vp_name)["width"]
    page = ctx.new_page()
    console, failed, scripts, apis = [], [], [], []
    # "Failed to load resource" repeats what failed-requests already reports
    page.on("console", lambda m: m.type == "error" and not m.text.startswith("Failed to load resource")
            and console.append(m.text[:240]))
    page.on("pageerror", lambda e: console.append(f"pageerror: {str(e)[:240]}"))
    page.on("requestfailed", lambda r: not NOISE.search(r.url) and failed.append(f"{r.method} {r.url} ({r.failure})"))
    page.on("response", lambda r: (r.status >= 400 and not NOISE.search(r.url)
                                   and failed.append(f"{r.status} {r.request.method} {r.url}"))
            or (r.request.resource_type == "script" and urlparse(r.url).hostname == urlparse(url).hostname
                and scripts.append(r))
            or (r.request.resource_type in ("xhr", "fetch") and r.request.method == "GET"
                and urlparse(r.url).hostname == urlparse(url).hostname and apis.append(r)))
    resp = page.goto(url, wait_until="load", timeout=45000)
    try:
        page.wait_for_load_state("networkidle", timeout=6000)
    except Exception:
        pass
    page.wait_for_timeout(800)
    if not host_allowed(page.url, allowed):
        page.close()
        fail(f"{url} redirected to {page.url}, which is not an allowed host. Stopped.")

    f = page.evaluate(PAGE_FACTS, [mobile, vp_width])
    page.evaluate(AXE_JS)
    violations = page.evaluate(AXE_RUN)
    f.update({"viewport": vp_name, "console_errors": console[:15], "failed_requests": failed[:15],
              "axe": [{k: v[k] for k in ("id", "impact", "count")} for v in violations]})
    links = f.pop("links")
    facts_out.append(f)
    P, V = url, vp_name

    # --- accessibility
    for v in violations:
        # ponytail: axe findings (names, contrast, ...) are a low-priority supplement: md only, no slide.
        # Raise one by hand only when it blocks a real task (e.g. keyboard trap in checkout).
        sev = "Low"
        conf = 8 if v["impact"] in ("critical", "serious") else 6
        node = v["nodes"][0] if v["nodes"] else {}
        cand(cands, f"axe:{v['id']}", "Accessibility", sev, conf, P, V,
             f"{v['help']} ({v['count']} element{'s' if v['count'] != 1 else ''})",
             {"impact": v["impact"], "nodes": v["nodes"], "help_url": v["helpUrl"]},
             f"WCAG 2.2 AA ({', '.join(v['tags']) or 'best practice'}) via axe-core rule {v['id']}",
             "Look at the element; confirm with a screen reader / keyboard where it matters.",
             selector=node.get("target"))
    if f["small"]:
        cand(cands, "tap-targets", "Accessibility", "Low", 6, P, V,
             f"{len(f['small'])}+ touch targets smaller than 24×24 px",
             f["small"], "WCAG 2.2 SC 2.5.8 Target Size (Minimum) 24×24 CSS px",
             "Check spacing: targets with 24px clear space around them pass.",
             selector=f["small"][0].split(" ")[0])

    # --- stability
    if console:
        cand(cands, "console-errors", "Functional", "Medium", 6, P, V,
             f"{len(console)} console error(s) on load", console[:5],
             "A clean load logs no errors", "Reload twice; find the source file in the stack trace.")
    if failed:
        five = [x for x in failed if x[:1] == "5"]
        cand(cands, "failed-requests", "Functional", "High" if five else "Medium", 7 if five else 6, P, V,
             f"{len(failed)} failed request(s) on load", failed[:6],
             "Every request the page makes on load should succeed",
             "Check whether the page still works; 404s on optional assets may be harmless.")

    # --- layout
    if f["overflow"]:
        cand(cands, "horizontal-scroll", "UI", "Medium", 8, P, V,
             f"Page scrolls sideways at {V}", f["overflow"],
             "Responsive layouts fit the viewport width (WCAG 1.4.10 Reflow at 320px)",
             "Swipe sideways on the device size; find the widest element.",
             selector=f["overflow"][0].split(" ")[0])
    if f["brokenImages"]:
        cand(cands, "broken-images", "UI", "Medium", 8, P, V, f"{len(f['brokenImages'])} image(s) fail to load",
             f["brokenImages"], "Images referenced by the page load", "Open the image URL.")

    # --- performance (dev servers are unbundled and unminified: numbers are indicative only)
    pc = 4 if dev else 7
    note = " (dev server: confirm on a production build)" if dev else ""
    if f["lcp"] and f["lcp"] > 2500:
        cand(cands, "lcp", "Performance", "Medium" if f["lcp"] > 4000 else "Low", pc, P, V,
             f"LCP {f['lcp']} ms{note}", {"lcp_ms": f["lcp"], "fcp_ms": f["fcp"], "ttfb_ms": f["ttfb"]},
             "Core Web Vitals: LCP good ≤ 2500 ms, poor > 4000 ms", "Measure 3 runs on the production build.")
    if f["cls"] > 0.1:
        cand(cands, "cls", "Performance", "Medium" if f["cls"] > 0.25 else "Low", 6, P, V,
             f"Layout shift CLS {f['cls']}", {"cls": f["cls"]},
             "Core Web Vitals: CLS good ≤ 0.1, poor > 0.25", "Watch the page load; find what moves.")
    if f["longTask"] > 200:
        cand(cands, "long-task", "Performance", "Low", pc, P, V,
             f"Main thread blocked {f['longTask']} ms{note}", {"longest_task_ms": f["longTask"]},
             "Core Web Vitals: INP good ≤ 200 ms; a long task delays every interaction",
             "Interact during load and see if the UI freezes.")
    js = f["bytes"].get("script", 0)
    if js > 500_000:
        cand(cands, "js-weight", "Performance", "Low", pc, P, V, f"{js // 1024} KB of JavaScript{note}",
             f["bytes"], "Performance budget: ≤ 500 KB JS per page (transfer size)",
             "Check the production bundle report.")

    # --- content (only once per page)
    if first:
        missing = [k for k, v in (("title", f["title"]), ("meta description", f["description"]),
                                  ("viewport meta", f["viewport"]), ("html lang", f["lang"]),
                                  ("og:title", f["og"]["title"]), ("og:image", f["og"]["image"])) if not v]
        if missing:
            cand(cands, "meta", "Content", "Low", 5 if dev else 7, P, V, f"Missing {', '.join(missing)}", f["og"],
                 "Pages carry a title, description, lang and share-card tags",
                 "View source on the deployed site: some servers add share tags at request time "
                 "(check the code for server-side meta injection before logging).")
        if f["h1"] != 1:
            cand(cands, "h1", "Accessibility", "Low", 5, P, V, f"{f['h1']} <h1> elements",
                 {"h1": f["h1"]}, "One main heading per page helps screen-reader navigation",
                 "Check the heading outline.")

    # --- links + security (first viewport only)
    if first and not a.no_links:
        origin = urlparse(url)
        seen, broken, skipped = set(), [], 0
        for href in links:
            u = urlparse(href)
            if u.scheme not in ("http", "https") or u.hostname != origin.hostname:
                continue
            clean = href.split("#")[0]
            if clean in seen or len(seen) >= a.max_links:
                continue
            if RISKY_LINK.search(clean):
                skipped += 1
                continue
            seen.add(clean)
            try:
                # never follow redirects: a 3xx is a working link, and following it could
                # leave the allowed hosts (e.g. an OAuth provider)
                r = ctx.request.head(clean, timeout=10000, max_redirects=0)
                if r.status in (404, 405, 501):  # some routes answer GET only
                    r = ctx.request.get(clean, timeout=10000, max_redirects=0)
                if r.status >= 400:
                    broken.append(f"{r.status} {clean}")
            except Exception as e:
                broken.append(f"ERR {clean} ({str(e)[:60]})")
        facts_out[-1]["links_checked"], facts_out[-1]["links_skipped_risky"] = len(seen), skipped
        if broken:
            cand(cands, "broken-links", "Functional", "Medium", 8, P, V, f"{len(broken)} broken link(s)",
                 broken[:8], "Links on the page lead somewhere (< 400)", "Click each link.")

    if first and resp is not None:
        h = {k.lower(): v for k, v in resp.headers.items()}
        https = urlparse(url).scheme == "https"
        miss = []
        if "content-security-policy" not in h:
            miss.append("Content-Security-Policy")
        if h.get("x-content-type-options", "").lower() != "nosniff":
            miss.append("X-Content-Type-Options: nosniff")
        if "referrer-policy" not in h:
            miss.append("Referrer-Policy")
        if "x-frame-options" not in h and "frame-ancestors" not in h.get("content-security-policy", ""):
            miss.append("X-Frame-Options / CSP frame-ancestors")
        if https and "strict-transport-security" not in h:
            miss.append("Strict-Transport-Security")
        if miss:
            cand(cands, "security-headers", "Security", "Low" if dev else "Medium", 3 if dev else 7, P, V,
                 f"Missing security headers: {', '.join(miss)}",
                 {"missing": miss, "note": "dev servers rarely set these" if dev else ""},
                 "OWASP Secure Headers Project", "Check the production host config (e.g. netlify.toml, _headers, nginx).")
        weak = []
        for c in ctx.cookies(url):
            if re.search(r"sess|token|auth|sid|jwt", c["name"], re.I) and not c.get("httpOnly"):
                weak.append(f"{c['name']}: not HttpOnly")
            if https and not c.get("secure"):
                weak.append(f"{c['name']}: not Secure")
            if c.get("sameSite") == "None" and not c.get("secure"):
                weak.append(f"{c['name']}: SameSite=None without Secure")
        if weak:
            cand(cands, "cookie-flags", "Security", "Medium", 6, P, V, "Weak cookie flags", weak,
                 "OWASP Session Management: session cookies are HttpOnly, Secure, SameSite",
                 "Check which cookie carries the session.")
        hits = []
        for r in scripts[:40]:
            try:
                body = r.text()
            except Exception:
                continue
            for name, rx in SECRET_PATTERNS.items():
                m = rx.search(body)
                if m:
                    hits.append(f"{name} in {r.url} ({m.group(0)[:8]}…)")
        if hits:
            cand(cands, "secrets-in-js", "Security", "Critical", 7, P, V, "Secret-looking keys in client JavaScript",
                 hits[:5], "Secrets must never ship to the browser (OWASP A02/A05)",
                 "Confirm the key is real and live; if so it must be rotated, not just removed.")
        leak_checks(ctx, page, url, scripts, apis, cands, P, V, dev, a.role, a.security)
    page.close()


# ---------------------------------------------------------------- leaks (read-only)

# Files that must never be served. Each is fetched once per origin with GET and no
# redirects; the body must match the signature, so an SPA fallback page never counts.
EXPOSED = [
    ("/.env", re.compile(r"(?m)^[A-Z][A-Z0-9_]{2,}=\S"), "Critical"),
    ("/.env.production", re.compile(r"(?m)^[A-Z][A-Z0-9_]{2,}=\S"), "Critical"),
    ("/.git/HEAD", re.compile(r"^ref: refs/"), "Critical"),
    ("/.git/config", re.compile(r"\[core\]"), "Critical"),
    ("/actuator/env", re.compile(r'"(propertySources|activeProfiles)"'), "Critical"),
    ("/backup.sql", re.compile(r"(CREATE TABLE|INSERT INTO)", re.I), "Critical"),
    ("/dump.sql", re.compile(r"(CREATE TABLE|INSERT INTO)", re.I), "Critical"),
    ("/config.json", re.compile(r'"[^"]*(secret|password|private|api_?key)[^"]*"\s*:', re.I), "High"),
    ("/phpinfo.php", re.compile(r"PHP Version|phpinfo\(\)"), "High"),
    ("/server-status", re.compile(r"Apache Server Status"), "Medium"),
    ("/swagger.json", re.compile(r'"(swagger|openapi)"\s*:'), "Medium"),
    ("/openapi.json", re.compile(r'"(swagger|openapi)"\s*:'), "Medium"),
    ("/v3/api-docs", re.compile(r'"(swagger|openapi)"\s*:'), "Medium"),
    ("/.DS_Store", re.compile(r"Bud1"), "Low"),
]
JWT = re.compile(r"eyJ[\w-]{8,}\.([\w-]{8,})\.[\w-]*")
SENSITIVE_KEY = re.compile(r"token|jwt|secret|password|passwd|session|auth|apikey|api_key", re.I)
PII_IN_URL = re.compile(r"[?&](token|access_token|id_token|session|password|email|phone|tel|citizen_?id)=", re.I)
EVIL_ORIGIN = "https://qa-lens-cors-check.example"
_origins_done: set = set()

STORAGE_JS = """() => {
  const dump = s => { const o = {}; try { for (let i = 0; i < s.length; i++) { const k = s.key(i); o[k] = (s.getItem(k) || '').slice(0, 2000); } } catch (e) {} return o; };
  return { local: dump(localStorage), session: dump(sessionStorage) };
}"""


def _mask(v: str) -> str:
    return v[:4] + "…" if len(v) > 4 else "…"


def _jwt_claims(token_body: str) -> dict:
    import base64
    try:
        return json.loads(base64.urlsafe_b64decode(token_body + "=" * (-len(token_body) % 4)))
    except Exception:
        return {}


def leak_checks(ctx, page, url, scripts, apis, cands, P, V, dev, role, security=False) -> None:
    """Default: passive, only what the page itself loaded. --security adds requests the
    page never makes (known internal paths, a foreign Origin): opt-in only."""
    origin = "{0.scheme}://{0.netloc}".format(urlparse(url))

    # 1. exposed files (--security) and source maps (once per origin)
    if origin not in _origins_done:
        _origins_done.add(origin)
        for path, sig, sev in (EXPOSED if security else []):
            try:
                r = ctx.request.get(origin + path, timeout=8000, max_redirects=0)
                if r.status != 200 or int(r.headers.get("content-length") or 0) > 5_000_000:
                    continue
                body = r.text()[:20000]
            except Exception:
                continue
            if sig.search(body):
                cand(cands, "exposed-file", "Security", sev, 8, origin + path, V,
                     f"{path} is publicly readable",
                     {"status": 200, "matched": sig.pattern[:60], "first_line": _mask(body.strip().split("\n")[0])},
                     "OWASP A05 Security Misconfiguration: internal files are never served",
                     "Open it once in the browser; never copy values into the report. Any secret in it "
                     "must be rotated.")
        maps = []
        for r in scripts[:20]:
            ref = r.headers.get("sourcemap") or r.headers.get("x-sourcemap")
            if not ref:
                try:
                    m = re.search(r"//# sourceMappingURL=(\S+)\s*$", r.text()[-400:])
                    ref = m.group(1) if m and not m.group(1).startswith("data:") else None
                except Exception:
                    ref = None
            if ref:
                mu = urljoin(r.url, ref)
                try:
                    st = ctx.request.head(mu, timeout=8000, max_redirects=0).status
                    if st in (404, 405, 501):  # some servers answer GET only
                        st = ctx.request.get(mu, timeout=8000, max_redirects=0).status
                    if st == 200:
                        maps.append(mu)
                except Exception:
                    pass
        if maps:
            cand(cands, "source-maps", "Security", "Low" if dev else "Medium", 3 if dev else 7, P, V,
                 f"{len(maps)} source map(s) served", maps[:5],
                 "Production builds do not serve source maps (full source, comments, internal URLs)",
                 "Check on the production build; dev servers always serve them.")

    # 2. tokens and personal data the browser keeps where scripts can read them
    store = page.evaluate(STORAGE_JS)
    found, weak_jwt = [], []
    for kind, kv in store.items():
        for k, v in kv.items():
            jm = JWT.search(v)
            if jm or (SENSITIVE_KEY.search(k) and len(v) >= 16):
                found.append(f"{kind}Storage['{k}'] = {_mask(v)}")
            if jm:
                claims = _jwt_claims(jm.group(1))
                if claims and "exp" not in claims:
                    weak_jwt.append(f"{kind}Storage['{k}']: JWT without exp")
                pii = [c for c in claims if re.search(r"pass|secret|phone|citizen|national|card", c, re.I)]
                if pii:
                    weak_jwt.append(f"{kind}Storage['{k}']: JWT payload carries {pii}")
    if found:
        cand(cands, "token-in-storage", "Security", "Medium", 6, P, V,
             "Session token readable by page scripts (Web Storage)", found[:5],
             "OWASP ASVS V3: session tokens in HttpOnly cookies, not storage any XSS can read",
             "Confirm it is the session/refresh token, not a public id.")
    if weak_jwt:
        cand(cands, "jwt-claims", "Security", "Medium", 6, P, V, "JWT without expiry or with sensitive claims",
             weak_jwt[:5], "RFC 8725 / OWASP JWT: tokens expire and carry no secrets or personal data",
             "Decode the token (payload only) and check exp and the claims.")
    in_url = [u for u in [page.url] + [r.url for r in apis] if PII_IN_URL.search(u)]
    if in_url:
        cand(cands, "sensitive-in-url", "Security", "Medium", 6, P, V, "Token or personal data in a URL",
             [re.sub(r"=([^&]{4})[^&]*", r"=\1…", u) for u in in_url[:5]],
             "OWASP: secrets and personal data stay out of URLs (logs, Referer, history)",
             "Check whether the value is real (token, email) or harmless.")

    # 3. caching of the APIs this page called (their own responses), and CORS (--security)
    cors, cache = [], []
    for r in apis[:5]:
        h = {k.lower(): v for k, v in r.headers.items()}
        cc = h.get("cache-control", "").lower()
        if role and r.status == 200 and "no-store" not in cc and "private" not in cc:
            cache.append(f"{urlparse(r.url).path}: Cache-Control={cc or '(none)'}")
        if not security:
            continue
        # replay with the page's own auth header (bearer tokens are not in the cookie jar)
        auth = {k: v for k, v in r.request.headers.items() if k.lower() == "authorization"}
        try:
            rr = ctx.request.get(r.url, headers={**auth, "Origin": EVIL_ORIGIN}, timeout=8000, max_redirects=0)
        except Exception:
            continue
        h = {k.lower(): v for k, v in rr.headers.items()}
        acao, cred = h.get("access-control-allow-origin", ""), h.get("access-control-allow-credentials", "")
        if acao == EVIL_ORIGIN or (acao == "*" and cred.lower() == "true"):
            cors.append(f"{urlparse(r.url).path}: ACAO={acao} credentials={cred or '-'}")
    if cors:
        cred = any("credentials=true" in c for c in cors)
        cand(cands, "cors", "Security", "High" if cred else "Low", 8 if cred else 6, P, V,
             "API trusts any Origin" + (" with credentials" if cred else ""), cors,
             "OWASP A05: CORS allows only known origins; never reflect Origin with credentials",
             "curl -H 'Origin: https://evil.example' -i <api>: is the origin echoed back?")
    if cache:
        cand(cands, "cache-private", "Security", "Low", 5, P, V, "Signed-in API responses are cacheable", cache,
             "OWASP ASVS V8.2: responses with personal data send Cache-Control: no-store",
             "Check the response carries this user's data.")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--root")
    p.add_argument("--url", action="append", default=[], help="page to probe (repeatable)")
    p.add_argument("--pages", help="text file with one URL per line")
    p.add_argument("--viewports", help="comma list, default from config or 1440x900,390x844")
    p.add_argument("--production-build", action="store_true",
                   help="the target is a production build: trust performance numbers")
    p.add_argument("--no-links", action="store_true")
    p.add_argument("--max-links", type=int, default=40)
    p.add_argument("--channel")
    p.add_argument("--role", help="probe signed in as this role (auth.py)")
    p.add_argument("--security", action="store_true",
                   help="security mode (only when the user asked for it): also request known internal "
                        "paths (.env, .git, actuator, ...) and replay APIs with a foreign Origin (CORS)")
    a = p.parse_args()

    root, _ = resolve_root(a.root)
    cfg = load_config(root)
    store = load_store(root)
    urls = list(a.url)
    if a.pages:
        urls += [ln.strip() for ln in Path(a.pages).read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not urls:
        fail("Give at least one --url (or --pages).")
    allowed = cfg.get("allowed_hosts", [])
    for u in urls:
        if not host_allowed(u, allowed):
            fail(f"{u} is not localhost/*.test or in allowed_hosts; ask the user first.")
    vps = (a.viewports or ",".join(cfg.get("viewports", ["1440x900", "390x844"]))).split(",")
    auth = role_state(root, a.role, cfg)

    from playwright.sync_api import sync_playwright
    cands, facts = [], []
    with sync_playwright() as pw:
        browser = launch(pw, a.channel or cfg.get("browser_channel", "msedge"), headed=False)
        for vi, vp in enumerate(vps):
            size = parse_viewport(vp)
            mobile = size["width"] < 768
            ctx = browser.new_context(viewport=size, is_mobile=mobile, has_touch=mobile, locale="th-TH",
                                      **({"storage_state": str(auth)} if auth.exists() else {}))
            ctx.add_init_script(PERF_INIT)
            for u in urls:
                host = urlparse(u).hostname or ""
                dev = bool(LOCAL.match(host)) and not a.production_build
                try:
                    probe_page(ctx, u, vp, mobile, vi == 0, cands, facts, a, allowed, dev)
                except SystemExit:
                    raise
                except Exception as e:
                    facts.append({"url": u, "viewport": vp, "error": str(e).splitlines()[0][:200]})
            ctx.close()
        browser.close()

    # Merge the same check on the same page across viewports, keep the strongest.
    merged = {}
    for c in cands:
        key = (c["check"], c["page"])
        if key in merged:
            m = merged[key]
            m["viewports"] = sorted(set(m["viewports"] + [c["viewport"]]))
            m["confidence"] = max(m["confidence"], c["confidence"])
        else:
            merged[key] = {**c, "viewports": [c["viewport"]]}
    # Then the same finding on several pages (a shared script, a header, a site-wide
    # header policy) becomes one candidate listing every page.
    by_evidence = {}
    for m in merged.values():
        m.pop("viewport", None)
        key = (m["check"], json.dumps(m["evidence"], sort_keys=True, ensure_ascii=False))
        if key in by_evidence:
            b = by_evidence[key]
            b["pages"].append(m["page"])
            b["viewports"] = sorted(set(b["viewports"] + m["viewports"]))
            b["confidence"] = max(b["confidence"], m["confidence"])
        else:
            by_evidence[key] = {**m, "pages": [m["page"]]}
    merged = {i: v for i, v in enumerate(by_evidence.values())}
    for m in merged.values():
        if len(m["pages"]) > 1:
            m["title"] += f" (on {len(m['pages'])} pages)"
    order = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
    final = sorted(merged.values(), key=lambda c: (order[c["severity"]], -c["confidence"]))
    for i, c in enumerate(final, 1):
        c["cid"] = f"P{i:02d}"

    od = out_dir(root, cfg)
    run = store["runs"][-1]["id"] if store["runs"] else "R0"
    dest = od / "probes" / f"{run}-{dt.datetime.now():%Y%m%d-%H%M%S}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps({"urls": urls, "viewports": vps, "pages": facts, "candidates": final},
                               ensure_ascii=False, indent=2), encoding="utf-8")
    out({"ok": True, "report": str(dest), "pages_probed": len(urls), "viewports": vps,
         "errors": [f for f in facts if "error" in f],
         "candidates": [{k: c[k] for k in ("cid", "check", "severity", "confidence", "title", "page", "viewports")}
                        for c in final],
         "next": "Verify each candidate (look, reproduce, check the code) before qa_lens.py add. "
                 "Confidence < 5 goes to the appendix; dismiss false positives in your notes."})


if __name__ == "__main__":
    main()
