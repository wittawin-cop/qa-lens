#!/usr/bin/env python3
"""qa-lens store: init a run, add/update bugs, render qa-lens.md, check consistency.

qa-lens.json is the single source of truth. qa-lens.md, images/<ID>.png and the deck
are all keyed by the bug code this script assigns.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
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
    (od / ".gitignore").write_text(".work/\n_rejected/\n.auth/\n", encoding="utf-8")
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
    save_store(root, data)
    render(root, data)
    out({"ok": True, "root": str(root), "root_reason": why, "output_dir": str(od),
         "run": run_id, "run_reused": reused, "existing_bugs": len(data["bugs"]),
         "open_bugs": [b["id"] for b in data["bugs"] if b["status"] in ("Open", "Retest")],
         "config_found": bool(cfg)})


def _normalize_category(cat: str) -> str:
    for name, prefix in CATEGORIES.items():
        if cat.strip().lower() in (name.lower(), prefix.lower()):
            return name
    fail(f"Unknown category {cat!r}", allowed=list(CATEGORIES))


def cmd_add(a) -> None:
    root, _ = resolve_root(a.root)
    data = load_store(root)
    bug = json.loads(Path(a.json).read_text(encoding="utf-8")) if a.json else json.loads(a.data)
    sev = bug.get("severity", "").capitalize()
    if sev not in SEVERITIES:
        fail(f"Unknown severity {bug.get('severity')!r}", allowed=SEVERITIES)
    cat = "Improvement" if sev == "Suggestion" else _normalize_category(bug.get("category", ""))
    for f in ("title", "page"):
        if not bug.get(f):
            fail(f"Missing required field: {f}")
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
        "image": f"images/{bid}.png",
        "found_run": data["runs"][-1]["id"] if data["runs"] else "",
        "history": [{"date": now(), "event": "created"}],
    }
    data["bugs"].append(record)
    save_store(root, data)
    render(root, data)
    out({"ok": True, "id": bid, "image_path": str(out_dir(root) / record["image"])})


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
            if k in ("status", "severity"):
                fail(f"Use --{k} for {k!r} so the value is validated")
            bug[k] = json.loads(v) if v[:1] in "[{" else v
            changes.append(k)
    bug["history"].append({"date": now(), "event": ", ".join(changes) or "touched",
                           "run": data["runs"][-1]["id"] if data["runs"] else ""})
    save_store(root, data)
    render(root, data)
    out({"ok": True, "id": bug["id"], "changes": changes})


def cmd_render(a) -> None:
    root, _ = resolve_root(a.root)
    path = render(root, load_store(root))
    out({"ok": True, "report": str(path)})


def cmd_check(a) -> None:
    root, _ = resolve_root(a.root)
    data = load_store(root)
    od = out_dir(root)
    ids = {b["id"] for b in data["bugs"]}
    missing = [b["id"] for b in data["bugs"]
               if b["status"] in ("Open", "Retest") and not (od / b["image"]).exists()]
    orphans = sorted(p.stem for p in (od / "images").glob("*.png") if p.stem not in ids)
    md = (od / "qa-lens.md").read_text(encoding="utf-8") if (od / "qa-lens.md").exists() else ""
    not_in_md = [i for i in ids if f"### {i}:" not in md]
    no_repro = [b["id"] for b in data["bugs"]
                if b["category"] == "Functional" and not b["steps"]]
    no_spec = [b["id"] for b in data["bugs"] if b["status"] in ("Open", "Retest")
               and not (od / "specs" / f"{b['id']}.json").exists()]
    ok = not (missing or orphans or not_in_md)
    out({"ok": ok, "bugs": len(ids), "missing_images": missing, "orphan_images": orphans,
         "missing_in_md": not_in_md, "functional_without_steps": no_repro,
         "open_without_saved_spec (retest cannot replay)": no_spec})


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


def render(root: Path, data: dict) -> Path:
    od = out_dir(root)
    main_tpl = (TEMPLATES / "qa-lens.md").read_text(encoding="utf-8")
    bug_tpl = (TEMPLATES / "bug-entry.md").read_text(encoding="utf-8")
    bugs = sorted(data["bugs"], key=sort_key)
    open_bugs = [b for b in bugs if b["status"] in ("Open", "Retest")]

    counts = " · ".join(f"{SEVERITY_ICON[s]} **{s}** {sum(1 for b in open_bugs if b['severity'] == s)}"
                        for s in SEVERITIES)
    counts += f"  \nOpen/Retest: **{len(open_bugs)}** of {len(bugs)} total"

    rows = [f"| [{b['id']}](#{b['id'].lower()}) | {_cell(b['title'])} | "
            f"{SEVERITY_ICON[b['severity']]} {b['severity']} | {b['category']} | {b['status']} | "
            f"{_cell(b['page'])} | [{b['id']}.png]({b['image']}) |" for b in bugs]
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
            "suggested_fix": b["suggested_fix"] or "-", "image": b["image"],
            "notes": f"**Notes:** {b['notes']}" if b["notes"] else "",
        }))

    md = _fill(main_tpl, {
        "project": data["project"], "updated": now(), "severity_counts": counts,
        "summary_table": "\n".join(rows) or "| - | No bugs logged yet | | | | | |",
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
    s.set_defaults(fn=cmd_init)

    s = sub.add_parser("add", help="add a bug, prints its code")
    s.add_argument("--root"); g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--json", help="path to a bug JSON file"); g.add_argument("--data", help="inline JSON")
    s.set_defaults(fn=cmd_add)

    s = sub.add_parser("update", help="change a bug")
    s.add_argument("--root"); s.add_argument("--id", required=True)
    s.add_argument("--status"); s.add_argument("--severity"); s.add_argument("--add-url")
    s.add_argument("--note"); s.add_argument("--set", nargs="*", help="field=value ...")
    s.set_defaults(fn=cmd_update)

    s = sub.add_parser("render", help="rewrite qa-lens.md"); s.add_argument("--root")
    s.set_defaults(fn=cmd_render)

    s = sub.add_parser("check", help="verify md, images and codes match"); s.add_argument("--root")
    s.set_defaults(fn=cmd_check)

    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
