#!/usr/bin/env python3
"""Score a qa-lens run (or a probe report) against a case's answer key.

    python evals/score.py <qa-lens.json | probes/*.json> evals/<case>/answer-key.json

recall     = seeded bugs found / seeded bugs
precision  = findings that match a seeded bug or an acceptable extra / findings
unmatched  = findings that match nothing: either real unseeded issues or false positives;
             read them, the score cannot tell which
Matching is a keyword heuristic (regexes in the answer key) with one-to-one assignment, so
skim the mapping it prints before trusting a number.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

FIELDS = ("title", "actual", "expected", "oracle", "notes", "code_location", "check", "evidence")


def findings(path: Path) -> tuple[list[dict], str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if "candidates" in data:  # probe report
        return [{"id": c["cid"], "text": " | ".join(str(c.get(f, "")) for f in FIELDS)} for c in data["candidates"]], "probe"
    bugs = [b for b in data["bugs"] if b.get("status") not in ("Duplicate",)]
    return [{"id": b["id"], "low": (b.get("confidence") or 10) < 5,
             "text": " | ".join(str(b.get(f, "")) for f in FIELDS)} for b in bugs], "qa-lens"


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    found, kind = findings(Path(sys.argv[1]))
    key = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    seeded = key["seeded"]
    extras = [re.compile(x, re.I) for x in key.get("acceptable_extras", [])]

    # one-to-one: each finding claims the first unclaimed seeded bug it matches;
    # findings matching fewer seeded bugs go first, so specific findings win
    def hits(f):
        return [s for s in seeded if any(re.search(rx, f["text"], re.I) for rx in s["match"])]
    # maximum one-to-one matching (augmenting paths), so a finding that fits two seeded
    # bugs does not steal the one another finding could only have matched
    options = {f["id"]: [s["id"] for s in hits(f)] for f in found}
    owner = {}  # seeded id -> finding id

    def assign(fid, seen):
        for sid in options[fid]:
            if sid in seen:
                continue
            seen.add(sid)
            if sid not in owner or assign(owner[sid], seen):
                owner[sid] = fid
                return True
        return False
    for f in found:
        assign(f["id"], set())
    claimed = dict(owner)
    mapping = {fid: sid for sid, fid in owner.items()}
    extra = [f["id"] for f in found if f["id"] not in mapping and any(rx.search(f["text"]) for rx in extras)]
    unmatched = [f["id"] for f in found if f["id"] not in mapping and f["id"] not in extra]

    recall = len(claimed) / len(seeded) if seeded else 0
    precision = (len(mapping) + len(extra)) / len(found) if found else 0
    result = {
        "kind": kind, "findings": len(found), "seeded": len(seeded),
        "recall": round(recall, 2), "precision": round(precision, 2),
        "found": {s["id"]: f"{claimed[s['id']]} ← {s['what']}" for s in seeded if s["id"] in claimed},
        "missed": {s["id"]: f"{s['what']} ({s['where']})" for s in seeded if s["id"] not in claimed},
        "acceptable_extras": extra, "unmatched_review_these": unmatched,
    }
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
