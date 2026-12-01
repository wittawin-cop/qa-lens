#!/usr/bin/env python3
"""qa-lens store: init a run, add/update bugs, render qa-lens.md, check consistency.

qa-lens.json is the single source of truth. qa-lens.md, images/<ID>.png and the deck
are all keyed by the bug code this script assigns.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
TEMPLATES = SKILL_DIR / "templates"

SEVERITIES = ["Critical", "High", "Medium", "Low", "Suggestion"]
SEVERITY_ICON = {"Critical": "🔴", "High": "🟠", "Medium": "🟡", "Low": "🔵", "Suggestion": "⚪"}
CATEGORIES = {
    "Functional": "F", "UI": "U", "Accessibility": "A", "Performance": "P",
    "Security": "S", "Content": "C", "Improvement": "I",
}
STATUSES = ["Open", "Retest", "Fixed", "Won't fix", "Duplicate"]
LOW_CONFIDENCE = 5  # below this a finding goes to the appendix, not the report body or deck
# SFDIPOT (Heuristic Test Strategy Model): the product elements a test plan should cover
ELEMENTS = ["Structure", "Function", "Data", "Interfaces", "Platform", "Operations", "Time"]
RISKS = ["High", "Medium", "Low"]
COVERAGE_STATUSES = ["Planned", "Tested", "Partly tested", "Not tested", "Blocked"]
COVERAGE_ICON = {"Planned": "⬜", "Tested": "✅", "Partly tested": "🟨", "Not tested": "⬜", "Blocked": "⛔"}


def is_low_confidence(b: dict) -> bool:
    c = b.get("confidence")
    return isinstance(c, int) and c < LOW_CONFIDENCE


# Low findings in these categories are read as text (a header, a number, a missing name):
# listed in qa-lens.md, no screenshot, never a deck slide. UI and Functional Low keep both.
MD_ONLY_LOW = {"Accessibility", "Content", "Performance", "Security"}


def is_md_only(b: dict) -> bool:
    return b.get("severity") == "Low" and b.get("category") in MD_ONLY_LOW


def has_text_evidence(b: dict) -> bool:
    """A curl repro or captured text (headers, response, masked secret) stands in for a screenshot."""
    return bool(b.get("repro_curl") or b.get("evidence"))


SECRET_RES = [
    re.compile(r"(?i)((?:authorization|cookie|set-cookie|x-api-key)\s*:\s*(?:bearer\s+|basic\s+)?)([^\n]+)"),
    re.compile(r"(?i)((?:password|passwd|pwd|secret|token|api[_-]?key|private[_-]?key|client[_-]?secret)"
               r"\w*[\\\"']*\s*[:=]\s*[\\\"']*)([^\s\\\"',}&]{4,})"),
    re.compile(r"()(eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]*)"),  # JWT
    re.compile(r"()(AKIA[0-9A-Z]{16}|AIza[\w-]{35}|sk_live_\w{24,}|gh[pousr]_\w{36,}|xox[baprs]-[\w-]{10,})"),
]


def mask_secrets(text: str) -> str:
    """Keep at most the first 4 characters of anything that looks like a secret.
    Session placeholders (<COOKIE:role>, <TOKEN:role>) are left as they are."""
    if not text:
        return text

    def sub(m):
        v = m.group(2)
        return m.group(0) if v.startswith("<") else m.group(1) + v[:4] + "…[masked]"
    for rx in SECRET_RES:
        text = rx.sub(sub, text)
    return text


def _confidence(v) -> int:
    try:
        c = int(v)
    except (TypeError, ValueError):
        c = 0
    if not 1 <= c <= 10:
        fail("confidence must be a whole number 1-10 (10 = verified in code and reproduced twice; "
             "5-6 = plausible, could be wrong; below 5 goes to the appendix)")
    return c


def out(obj) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def fail(msg: str, **extra) -> None:
    out({"ok": False, "error": msg, **extra})
    sys.exit(1)


def now() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M")


# ---------------------------------------------------------------- root resolution

def _is_workspace(name: str) -> bool:
    return name.lower().endswith("workspace")


def _git_root(start: Path) -> Path | None:
    try:
        r = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=start,
                           capture_output=True, text=True, timeout=10)
        return Path(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else None
    except (OSError, subprocess.SubprocessError):
        return None


def resolve_root(explicit: str | None) -> tuple[Path, str]:
    if explicit:
        return Path(explicit).resolve(), "--root"
    cwd = Path.cwd()
    if _is_workspace(cwd.name):
        return cwd, "current folder name ends with 'workspace'"
    matches = sorted(p for p in cwd.iterdir() if p.is_dir() and _is_workspace(p.name))
    if len(matches) == 1:
        return matches[0].resolve(), "only child folder ending with 'workspace'"
    if len(matches) > 1:
        fail("Several workspace folders found; ask the user and pass --root.",
             candidates=[str(m) for m in matches])
    git = _git_root(cwd)
    if git:
        return git, "git root"
    return cwd, "current folder (no workspace folder, no git repo)"


LOCAL_HOST = __import__("re").compile(r"^(localhost|127\.0\.0\.1|\[?::1\]?|.*\.localhost|.*\.test)$", __import__("re").I)


def host_of(url: str) -> str:
    from urllib.parse import urlparse
    return (urlparse(url).hostname or "").lower()


def run_mode(base_url: str, cfg: dict, staging_approved: bool = False) -> dict:
    """What a run may do to DATA (code is never edited in any mode).

    sandbox   localhost / *.test: create and change QA- test data freely
    staging   a host in allowed_hosts: data changes only after one approval per run
    read-only anything else, or when the config says "mode": "read-only"
    """
    host = host_of(base_url)
    if cfg.get("mode") == "read-only":
        mode = "read-only"
    elif base_url.startswith("file:") or LOCAL_HOST.match(host or ""):
        mode = "sandbox"
    elif host in {h.lower() for h in cfg.get("allowed_hosts", [])}:
        mode = "staging"
    else:
        mode = "read-only"
    may_change = mode == "sandbox" or (mode == "staging" and staging_approved)
    return {"mode": mode, "may_change_data": may_change, "staging_approved": staging_approved}


def current_mode(root: Path, cfg: dict | None = None) -> dict:
    cfg = load_config(root) if cfg is None else cfg
    p = (out_dir(root, cfg) / "qa-lens.json")
    if not p.exists():
        return run_mode(cfg.get("base_url", ""), cfg)
    run = (json.loads(p.read_text(encoding="utf-8")).get("runs") or [{}])[-1]
    return run_mode(run.get("base_url", ""), cfg, run.get("staging_approved", False))


def load_env_qa(root: Path) -> dict:
    """KEY=VALUE pairs from <root>/.env.qa (git-ignored test credentials). Never printed."""
    p = root / ".env.qa"
    env = {}
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def role_state(root: Path, role: str | None, cfg: dict | None = None) -> Path:
    auth = out_dir(root, cfg) / ".auth"
    return auth / (f"{role}.json" if role else "state.json")


def load_config(root: Path) -> dict:
    p = root / "qa-lens.config.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def out_dir(root: Path, cfg: dict | None = None) -> Path:
    cfg = load_config(root) if cfg is None else cfg
    return (root / cfg.get("output_dir", "qa-lens")).resolve()


def store_path(root: Path) -> Path:
    return out_dir(root) / "qa-lens.json"


def load_store(root: Path) -> dict:
    p = store_path(root)
    if not p.exists():
        fail(f"{p} not found; run `qa_lens.py init` first.")
    return json.loads(p.read_text(encoding="utf-8"))


def save_store(root: Path, data: dict) -> None:
    p = store_path(root)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)


# ---------------------------------------------------------------- commands

def cmd_init(a) -> None:
    root, why = resolve_root(a.root)
    cfg = load_config(root)
    od = out_dir(root, cfg)
    (od / "images").mkdir(parents=True, exist_ok=True)
    p = od / "qa-lens.json"
    if p.exists():
        data = json.loads(p.read_text(encoding="utf-8"))
    else:
        data = {"project": a.project or cfg.get("project") or root.name,
                "counters": {}, "runs": [], "bugs": []}
    (od / ".gitignore").write_text(".work/\n_rejected/\n.auth/\napi/\n", encoding="utf-8")
    base = a.base_url or cfg.get("base_url", "")
    last = data["runs"][-1] if data["runs"] else None
    today = dt.date.today().isoformat()
    if (last and not a.new_run and last["date"].startswith(today)
            and last["base_url"] == base and (a.env or "") == last.get("env", "")):
        run_id, reused = last["id"], True  # same day, same target: keep one run
    else:
        run_id, reused = f"R{len(data['runs']) + 1}", False
        data["runs"].append({"id": run_id, "date": now(), "base_url": base,
                             "env": a.env or "", "note": a.note or ""})
    run = data["runs"][-1]
    if a.approve_staging:
        run["staging_approved"] = True  # only after the user said yes in chat for this run
    mode = run_mode(base, cfg, run.get("staging_approved", False))
    run["mode"] = mode["mode"]
    save_store(root, data)
    render(root, data)
    roles = list((cfg.get("roles") or {}).keys())
    explain = {
        "sandbox": "local test environment: create/change QA- test data freely, call the API, "
                   "log in as every role. Still never: edit code, contact real outside services.",
        "staging": ("approved for this run: change only QA- data" if mode["may_change_data"] else
                    "ask the user ONCE whether this run may create/change QA- test data; "
                    "if yes, rerun init with --approve-staging"),
        "read-only": "look, never change data (not a known test host)",
    }[mode["mode"]]
    out({"ok": True, "root": str(root), "root_reason": why, "output_dir": str(od),
         "run": run_id, "run_reused": reused, "existing_bugs": len(data["bugs"]),
         "open_bugs": [b["id"] for b in data["bugs"] if b["status"] in ("Open", "Retest")],
         "mode": mode["mode"], "may_change_data": mode["may_change_data"], "mode_means": explain,
         "roles": roles, "env_qa_found": (root / ".env.qa").exists(),
         "config_found": bool(cfg),
         "next": "Tell the user the mode in one line before testing."})


def _normalize_category(cat: str) -> str:
    for name, prefix in CATEGORIES.items():
        if cat.strip().lower() in (name.lower(), prefix.lower()):
            return name
    fail(f"Unknown category {cat!r}", allowed=list(CATEGORIES))


def cmd_add(a) -> None:
    root, _ = resolve_root(a.root)
    data = load_store(root)
    src = Path(a.json) if a.json else None
    bug = json.loads(src.read_text(encoding="utf-8")) if src else json.loads(a.data)
    if src:  # the input file may hold raw evidence: mask it in place once it is read
        raw = src.read_text(encoding="utf-8")
        if mask_secrets(raw) != raw:
            src.write_text(mask_secrets(raw), encoding="utf-8")
    sev = bug.get("severity", "").capitalize()
    if sev not in SEVERITIES:
        fail(f"Unknown severity {bug.get('severity')!r}", allowed=SEVERITIES)
    cat = "Improvement" if sev == "Suggestion" else _normalize_category(bug.get("category", ""))
    for f in ("title", "page"):
        if not bug.get(f):
            fail(f"Missing required field: {f}")
    confidence = _confidence(bug.get("confidence"))
    oracle = str(bug.get("oracle", "")).strip()
    if sev != "Suggestion" and not oracle:
        fail("Missing 'oracle': say how you know this is wrong, e.g. 'spec.md 3.1 says ...', "
             "'WCAG 2.2 1.4.3 contrast 4.5:1', 'other pages do X', 'console error'.")
    area_id = str(bug.get("area", "")).strip()
    if area_id and not any(c["id"] == area_id for c in data.get("coverage", [])):
        fail(f"Unknown coverage area {area_id!r}", known=[c["id"] for c in data.get("coverage", [])])
    prefix = CATEGORIES[cat]
    n = data["counters"].get(prefix, 0) + 1
    data["counters"][prefix] = n
    bid = f"{prefix}{n}"
    url = bug.pop("url", None)
    urls = bug.pop("urls", []) or ([url] if url else [])
    record = {
        "id": bid, "title": bug["title"], "severity": sev, "category": cat, "status": "Open",
        "page": bug["page"], "urls": urls, "steps": bug.get("steps", []),
        "expected": bug.get("expected", ""), "actual": bug.get("actual", ""),
        "code_location": bug.get("code_location", ""),
        "suggested_fix": bug.get("suggested_fix", ""),
        "environment": bug.get("environment", {}), "notes": bug.get("notes", ""),
        "confidence": confidence, "oracle": oracle, "area": bug.get("area", ""),
        "role": bug.get("role", ""), "repro_curl": mask_secrets(bug.get("repro_curl", "")),
        "evidence": mask_secrets(str(bug.get("evidence", "")))[:4000],
        "image": f"images/{bid}.png",
        "found_run": data["runs"][-1]["id"] if data["runs"] else "",
        "history": [{"date": now(), "event": "created"}],
    }
    data["bugs"].append(record)
    for area in data.get("coverage", []):  # link the bug to its coverage area
        if record["area"] and area["id"] == record["area"] and bid not in area["bugs"]:
            area["bugs"].append(bid)
    save_store(root, data)
    render(root, data)
    out({"ok": True, "id": bid, "image_path": str(out_dir(root) / record["image"]),
         "appendix_only": is_low_confidence(record)})


def cmd_update(a) -> None:
    root, _ = resolve_root(a.root)
    data = load_store(root)
    bug = next((b for b in data["bugs"] if b["id"].upper() == a.id.upper()), None)
    if not bug:
        fail(f"No bug {a.id}", known=[b["id"] for b in data["bugs"]])
    changes = []
    if a.status:
        if a.status not in STATUSES:
            fail(f"Unknown status {a.status!r}", allowed=STATUSES)
        bug["status"] = a.status
        changes.append(f"status → {a.status}")
    if a.severity:
        sev = a.severity.capitalize()
        if sev not in SEVERITIES:
            fail(f"Unknown severity {a.severity!r}", allowed=SEVERITIES)
        bug["severity"] = sev
        changes.append(f"severity → {sev}")
    if a.confidence is not None:
        bug["confidence"] = _confidence(a.confidence)
        changes.append(f"confidence → {bug['confidence']}")
    if a.oracle:
        bug["oracle"] = a.oracle
        changes.append("oracle")
    if a.add_url and a.add_url not in bug["urls"]:
        bug["urls"].append(a.add_url)
        changes.append(f"url + {a.add_url}")
    if a.note:
        bug["notes"] = (bug["notes"] + "\n" if bug["notes"] else "") + f"[{now()}] {a.note}"
        changes.append("note")
    if a.set:
        for kv in a.set:
            k, _, v = kv.partition("=")
            if k in ("id", "image", "history", "found_run", "category"):
                fail(f"Field {k!r} cannot be set (the code prefix depends on the category; "
                     "for a wrong category mark this bug Duplicate and add a new one)")
            if k in ("status", "severity", "confidence", "oracle"):
                fail(f"Use --{k} for {k!r} so the value is validated")
            bug[k] = json.loads(v) if v[:1] in "[{" else v
            if k in ("evidence", "repro_curl", "notes"):
                bug[k] = mask_secrets(str(bug[k]))
            changes.append(k)
    bug["history"].append({"date": now(), "event": ", ".join(changes) or "touched",
                           "run": data["runs"][-1]["id"] if data["runs"] else ""})
    save_store(root, data)
    render(root, data)
    out({"ok": True, "id": bug["id"], "changes": changes})


def cmd_plan(a) -> None:
    """Set the test plan: coverage areas (merged by id, new ones numbered AR1, AR2, ...)."""
    root, _ = resolve_root(a.root)
    data = load_store(root)
    plan = json.loads(Path(a.json).read_text(encoding="utf-8")) if a.json else json.loads(a.data)
    areas = plan.get("areas", plan) if isinstance(plan, dict) else plan
    cov = data.setdefault("coverage", [])
    if isinstance(plan, dict) and plan.get("sources"):
        data["plan_sources"] = plan["sources"]
    added = []
    for ar in areas:
        if not ar.get("area"):
            fail("Each area needs 'area' (what is tested, e.g. 'Search by template number')")
        el = ar.get("element", "Function")
        if el not in ELEMENTS:
            fail(f"Unknown element {el!r}", allowed=ELEMENTS)
        risk = ar.get("risk", "Medium")
        if risk not in RISKS:
            fail(f"Unknown risk {risk!r}", allowed=RISKS)
        existing = next((c for c in cov if c["id"] == ar.get("id") or c["area"] == ar["area"]), None)
        if existing:
            existing.update({k: ar[k] for k in ("element", "risk", "source", "checks", "kind") if k in ar})
            continue
        aid = f"AR{len(cov) + 1}"
        cov.append({"id": aid, "area": ar["area"], "element": el, "risk": risk,
                    "source": ar.get("source", ""), "checks": ar.get("checks", []), "kind": ar.get("kind", ""),
                    "status": "Planned", "note": "", "bugs": []})
        added.append(aid)
    save_store(root, data)
    render(root, data)
    out({"ok": True, "added": added, "areas": len(cov),
         "missing_elements": [e for e in ELEMENTS if not any(c["element"] == e for c in cov)]})


def cmd_cover(a) -> None:
    """Record what happened to one coverage area."""
    root, _ = resolve_root(a.root)
    data = load_store(root)
    area = next((c for c in data.get("coverage", []) if c["id"].upper() == a.id.upper()), None)
    if not area:
        fail(f"No coverage area {a.id}", known=[c["id"] for c in data.get("coverage", [])])
    if a.status not in COVERAGE_STATUSES:
        fail(f"Unknown status {a.status!r}", allowed=COVERAGE_STATUSES)
    if a.status in ("Not tested", "Blocked", "Partly tested") and not a.note:
        fail("Say why in --note (e.g. 'needs LINE login', 'payment uses a real provider').")
    area["status"], area["note"] = a.status, a.note or area.get("note", "")
    if a.set_bugs is not None:  # replace the list (fixes a bug attached to the wrong area)
        area["bugs"] = list(a.set_bugs)
    for bid in a.bugs or []:
        if bid not in area["bugs"]:
            area["bugs"].append(bid)
    save_store(root, data)
    render(root, data)
    out({"ok": True, "id": area["id"], "status": area["status"]})


def cmd_data(a) -> None:
    """Ledger of test data this skill created, so the user knows what to clean up."""
    root, _ = resolve_root(a.root)
    data = load_store(root)
    ledger = data.setdefault("test_data", [])
    if a.what:
        ledger.append({"run": data["runs"][-1]["id"] if data["runs"] else "", "date": now(),
                       "what": a.what, "role": a.role or "", "where": a.where or ""})
        save_store(root, data)
        render(root, data)
    out({"ok": True, "items": len(ledger), "last": ledger[-5:]})


def cmd_render(a) -> None:
    root, _ = resolve_root(a.root)
    path = render(root, load_store(root))
    out({"ok": True, "report": str(path)})


def cmd_check(a) -> None:
    root, _ = resolve_root(a.root)
    data = load_store(root)
    od = out_dir(root)
    ids = {b["id"] for b in data["bugs"]}
    # low-confidence observations live in the appendix: no image, section or spec needed
    main = [b for b in data["bugs"] if not is_low_confidence(b)]
    missing = [b["id"] for b in main if b["status"] in ("Open", "Retest") and not is_md_only(b)
               and not has_text_evidence(b) and not (od / b["image"]).exists()]
    orphans = sorted(p.stem for p in (od / "images").glob("*.png") if p.stem not in ids)
    md = (od / "qa-lens.md").read_text(encoding="utf-8") if (od / "qa-lens.md").exists() else ""
    not_in_md = [b["id"] for b in main if f"### {b['id']}:" not in md]
    no_repro = [b["id"] for b in main
                if b["category"] == "Functional" and not b["steps"]]
    no_spec = [b["id"] for b in main if b["status"] in ("Open", "Retest") and not is_md_only(b)
               and not has_text_evidence(b) and not (od / "specs" / f"{b['id']}.json").exists()]
    no_conf = [b["id"] for b in data["bugs"] if b.get("confidence") is None]
    no_oracle = [b["id"] for b in data["bugs"] if b["severity"] != "Suggestion" and not b.get("oracle")]
    cov = data.get("coverage", [])
    unfinished = [c["id"] for c in cov if c["status"] == "Planned"]
    cfg = load_config(root)
    kinds = {c.get("kind") for c in cov}
    plan_gaps = []
    if len(cfg.get("roles") or {}) >= 2 and "authz" not in kinds:
        plan_gaps.append("roles are configured but no coverage area has kind 'authz' (role matrix / IDOR)")
    if "security" not in kinds:
        plan_gaps.append("no coverage area has kind 'security' (data in responses, browser storage, secrets)")
    if current_mode(root, cfg)["may_change_data"] and "flow" not in kinds:
        plan_gaps.append("data may be changed in this run but no area has kind 'flow' (state-changing journeys)")
    ok = not (missing or orphans or not_in_md or not cov or unfinished or plan_gaps)
    out({"ok": ok, "bugs": len(ids), "missing_images": missing, "orphan_images": orphans,
         "missing_in_md": not_in_md, "functional_without_steps": no_repro,
         "open_without_saved_spec (retest cannot replay)": no_spec,
         "no_test_plan (run qa_lens.py plan)": not cov,
         "coverage_areas_still_planned (mark each with qa_lens.py cover)": unfinished,
         "bugs_without_confidence": no_conf, "bugs_without_oracle": no_oracle,
         "plan_gaps": plan_gaps,
         "sfdipot_elements_not_in_plan": [e for e in ELEMENTS if cov and not any(c["element"] == e for c in cov)]})


# ---------------------------------------------------------------- rendering

def _fill(tpl: str, values: dict) -> str:
    for k, v in values.items():
        tpl = tpl.replace("{{" + k + "}}", str(v))
    return tpl


def _cell(s: str) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def sort_key(b: dict):
    num = int("".join(c for c in b["id"] if c.isdigit()) or 0)
    return (SEVERITIES.index(b["severity"]), b["id"][0], num)


WAITING, VERIFIED, CLOSED = "⏳ รอ QA ตรวจซ้ำ", "✅ QA ยืนยันแล้ว", "⛔"
TICK = __import__("re").compile(r"^\s*- \[[xX]\]\s+(?:~~)?\*\*([A-Z]+\d+)\*\*(.*)$")


def read_back_ticks(path: Path, data: dict) -> list[str]:
    """Boxes ticked in qa-lens.md by whoever fixed a bug (a developer or an AI agent).

    Only a NEW tick counts: a line the renderer itself wrote as ticked carries the waiting /
    verified / closed marker, so a bug QA reopened is not flipped back by its old line.
    A new tick on an Open bug makes it Retest (fixed, waiting for QA)."""
    if not path.exists():
        return []
    changed = []
    by_id = {b["id"]: b for b in data["bugs"]}
    for line in path.read_text(encoding="utf-8").splitlines():
        m = TICK.match(line)
        if not m or any(mark in m.group(2) for mark in (WAITING, VERIFIED, CLOSED)):
            continue
        b = by_id.get(m.group(1))
        if b and b["status"] == "Open":
            b["status"] = "Retest"
            b["history"].append({"date": now(), "event": "ticked as fixed in qa-lens.md → Retest",
                                 "run": data["runs"][-1]["id"] if data["runs"] else ""})
            changed.append(b["id"])
    return changed


def checklist(bugs: list[dict]) -> str:
    def line(b):
        head = f"**{b['id']}** {SEVERITY_ICON[b['severity']]} {b['severity']} · {_cell(b['title'])}"
        where = f" · `{b['code_location']}`" if b.get("code_location") else ""
        link = f" · [details](#{b['id'].lower()})"
        if b["status"] == "Open":
            reopened = any("Retest" in h.get("event", "") for h in b.get("history", []))
            again = " · ↩ retest ไม่ผ่าน ดู notes ใน details" if reopened else ""
            return f"- [ ] {head}{where}{again}{link}"
        if b["status"] == "Retest":
            return f"- [x] {head}{where} · {WAITING}{link}"
        if b["status"] == "Fixed":
            return f"- [x] ~~{head}~~ · {VERIFIED}{link}"
        return f"- [x] ~~{head}~~ · {CLOSED} {b['status']}{link}"
    order = {"Open": 0, "Retest": 1, "Fixed": 2}
    rows = sorted(bugs, key=lambda b: (order.get(b["status"], 3), sort_key(b)))
    if not rows:
        return "_No bugs logged yet._"
    todo = sum(1 for b in bugs if b["status"] == "Open")
    wait = sum(1 for b in bugs if b["status"] == "Retest")
    done = len(bugs) - todo - wait
    return (f"**{todo}** to fix · **{wait}** waiting for QA retest · **{done}** closed\n\n"
            + "\n".join(line(b) for b in rows))


def render(root: Path, data: dict) -> Path:
    od = out_dir(root)
    ticked = read_back_ticks(od / "qa-lens.md", data)
    if ticked:
        save_store(root, data)
    main_tpl = (TEMPLATES / "qa-lens.md").read_text(encoding="utf-8")
    bug_tpl = (TEMPLATES / "bug-entry.md").read_text(encoding="utf-8")
    every = sorted(data["bugs"], key=sort_key)
    low = [b for b in every if is_low_confidence(b)]
    bugs = [b for b in every if not is_low_confidence(b)]
    open_bugs = [b for b in bugs if b["status"] in ("Open", "Retest")]

    counts = " · ".join(f"{SEVERITY_ICON[s]} **{s}** {sum(1 for b in open_bugs if b['severity'] == s)}"
                        for s in SEVERITIES)
    counts += f"  \nOpen/Retest: **{len(open_bugs)}** of {len(bugs)} total"
    if low:
        counts += f" · {len(low)} low-confidence observation(s) in the appendix"

    conf = lambda b: f"{b['confidence']}/10" if b.get("confidence") else "-"  # noqa: E731
    # md-only accessibility bugs usually have no screenshot
    def img(b):
        if (od / b["image"]).exists() or not (is_md_only(b) or has_text_evidence(b)):
            return f"[{b['id']}.png]({b['image']})"
        return "-" if is_md_only(b) else "text evidence (below)"
    rows = [f"| [{b['id']}](#{b['id'].lower()}) | {_cell(b['title'])} | "
            f"{SEVERITY_ICON[b['severity']]} {b['severity']} | {b['category']} | {b['status']} | "
            f"{conf(b)} | {_cell(b['page'])} | {img(b)} |" for b in bugs]

    cov = data.get("coverage", [])
    if cov:
        done = sum(1 for c in cov if c["status"] in ("Tested", "Partly tested"))
        cov_rows = [f"| {c['id']} | {COVERAGE_ICON.get(c['status'], '')} {c['status']} | {_cell(c['area'])} | "
                    f"{c['element']} | {c['risk']} | {', '.join(c['bugs']) or '-'} | {_cell(c.get('note') or '-')} |"
                    for c in cov]
        gaps = [c for c in cov if c["status"] in ("Not tested", "Blocked", "Planned")]
        coverage = (f"Tested **{done} of {len(cov)}** planned areas"
                    + (f" · sources: {_cell(', '.join(data.get('plan_sources', [])))}" if data.get("plan_sources") else "")
                    + "\n\n| Area | Status | What | Element | Risk | Bugs | Note |\n|---|---|---|---|---|---|---|\n"
                    + "\n".join(cov_rows))
        if gaps:
            coverage += "\n\n**Not covered in this run:** " + "; ".join(
                f"{c['id']} {_cell(c['area'])} ({_cell(c.get('note') or c['status'])})" for c in gaps)
    else:
        coverage = "_No test plan recorded for this report._"

    appendix = ("_None._" if not low else
                "Findings with confidence below 5/10: worth a look, not confirmed enough to assign.\n\n"
                "| ID | Observation | Confidence | Why unsure / how to confirm |\n|---|---|---|---|\n"
                + "\n".join(f"| {b['id']} | {_cell(b['title'])} | {b['confidence']}/10 | "
                            f"{_cell(b.get('notes') or b.get('oracle') or '-')} |" for b in low))
    runs = [f"| {r['id']} | {r['date']} | {_cell(r['base_url'])} | {_cell(r['env'])} |"
            for r in data["runs"]]

    sections = []
    for b in bugs:
        env = b.get("environment") or {}
        sections.append(_fill(bug_tpl, {
            "id": b["id"], "anchor": b["id"].lower(), "title": b["title"],
            "severity": f"{SEVERITY_ICON[b['severity']]} {b['severity']}",
            "category": b["category"], "status": b["status"], "page": _cell(b["page"]),
            "urls": "<br>".join(f"<{u}>" for u in b["urls"]) or "-",
            "environment": _cell(" · ".join(str(v) for v in env.values() if v) or "-"),
            "code_location": f"`{b['code_location']}`" if b["code_location"] else "-",
            "found_run": b.get("found_run", "-"),
            "steps": "\n".join(f"{i}. {s}" for i, s in enumerate(b["steps"], 1)) or "-",
            "expected": b["expected"] or "-", "actual": b["actual"] or "-",
            "suggested_fix": b["suggested_fix"] or "-", "screenshot": img(b),
            "notes": f"**Notes:** {b['notes']}" if b["notes"] else "",
            "confidence": conf(b), "oracle": _cell(b.get("oracle") or "-"),
            "area": b.get("area") or "-",
            "role": b.get("role") or "-",
            "curl": (f"**Reproduce with curl** (replace `<COOKIE:role>` with that role's session):\n\n"
                     f"```bash\n{b['repro_curl']}\n```" if b.get("repro_curl") else "")
                    + (f"\n\n**Evidence** (secrets masked):\n\n```text\n{b['evidence']}\n```"
                       if b.get("evidence") else ""),
        }))

    md = _fill(main_tpl, {
        "project": data["project"], "updated": now(), "severity_counts": counts,
        "coverage": coverage, "appendix": appendix, "checklist": checklist(bugs),
        "test_data": ("_None recorded._" if not data.get("test_data") else
                      "Created by qa-lens (named `QA-…`), kept for inspection; remove when done.\n\n"
                      "| Run | What | Role | Where |\n|---|---|---|---|\n"
                      + "\n".join(f"| {t['run']} | {_cell(t['what'])} | {t.get('role') or '-'} | "
                                  f"{_cell(t.get('where') or '-')} |" for t in data["test_data"])),
        "summary_table": "\n".join(rows) or "| - | No bugs logged yet | | | | | | |",
        "runs_table": "\n".join(runs) or "| - | | | |",
        "bug_sections": "\n".join(sections) or "_No bugs logged yet._",
    })
    path = od / "qa-lens.md"
    path.write_text(md, encoding="utf-8")
    return path


# ---------------------------------------------------------------- cli

def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init", help="find root, create folders, start a run")
    s.add_argument("--root"); s.add_argument("--base-url"); s.add_argument("--env")
    s.add_argument("--project"); s.add_argument("--note")
    s.add_argument("--new-run", action="store_true", help="start a new run even on the same day")
    s.add_argument("--approve-staging", action="store_true",
                   help="the user said yes in chat: this staging run may change QA- test data")
    s.set_defaults(fn=cmd_init)

    s = sub.add_parser("add", help="add a bug, prints its code")
    s.add_argument("--root"); g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--json", help="path to a bug JSON file"); g.add_argument("--data", help="inline JSON")
    s.set_defaults(fn=cmd_add)

    s = sub.add_parser("update", help="change a bug")
    s.add_argument("--root"); s.add_argument("--id", required=True)
    s.add_argument("--status"); s.add_argument("--severity"); s.add_argument("--add-url")
    s.add_argument("--note"); s.add_argument("--set", nargs="*", help="field=value ...")
    s.add_argument("--confidence", type=int); s.add_argument("--oracle")
    s.set_defaults(fn=cmd_update)

    s = sub.add_parser("plan", help="set the test plan (coverage areas)")
    s.add_argument("--root"); g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--json", help="path to a plan JSON file"); g.add_argument("--data", help="inline JSON")
    s.set_defaults(fn=cmd_plan)

    s = sub.add_parser("cover", help="record the outcome of one coverage area")
    s.add_argument("--root"); s.add_argument("--id", required=True)
    s.add_argument("--status", required=True, help=" | ".join(COVERAGE_STATUSES))
    s.add_argument("--note"); s.add_argument("--bugs", nargs="*", help="add these bug codes")
    s.add_argument("--set-bugs", nargs="*", help="replace the bug list (empty = clear)")
    s.set_defaults(fn=cmd_cover)

    s = sub.add_parser("data", help="record test data you created (no --what = list)")
    s.add_argument("--root"); s.add_argument("--what", help="e.g. 'booking QA-0412 room 3F-A (id 981)'")
    s.add_argument("--role"); s.add_argument("--where", help="page or endpoint used")
    s.set_defaults(fn=cmd_data)

    s = sub.add_parser("render", help="rewrite qa-lens.md"); s.add_argument("--root")
    s.set_defaults(fn=cmd_render)

    s = sub.add_parser("check", help="verify md, images and codes match"); s.add_argument("--root")
    s.set_defaults(fn=cmd_check)

    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
