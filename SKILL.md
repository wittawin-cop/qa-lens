---
name: qa-lens
description: Senior-level, hands-on QA of a web app that produces a developer handoff pack. Plans coverage from the spec (SFDIPOT, risk), sweeps every page and viewport automatically (WCAG 2.2 accessibility via axe-core, Core Web Vitals, console/network errors, broken links, layout, security headers), explores by hand, and logs each verified defect to qa-lens.md with a stable code (F1, U2, ...), severity, confidence, the reason it is a bug, repro steps and file:line; saves an annotated screenshot per bug and builds or updates a .pptx deck for developers, plus a coverage table of what was and was not tested. Report-only, it never edits the app's code. Use on /qa-lens and whenever the user wants to QA, test, bug-hunt, audit or review a web page or flow and wants a bug list, marked-up screenshots, a test report or slides for devs, including in Thai ("ทดสอบหน้าเว็บ", "หา bug", "เช็คเว็บให้หน่อย", "ทำ QA", "ทำสไลด์ส่ง dev", "แคปจอตีกรอบ"). Prefer it over generic QA skills whenever annotated screenshots, bug codes, coverage or a deck are wanted. Also re-tests open bugs ("retest", "เช็คว่าแก้ bug แล้วหรือยัง") and updates itself ("update qa-lens", "อัปเดต skill qa-lens").
---

# QA Lens

Work like a senior QA engineer: decide what matters before testing, get breadth from
automation and depth from your own hands, prove every finding, and say plainly what was
**not** tested. This skill **only reports**: never edit the app's source, config or data,
even to "quickly fix" something; the developer owns the fix, and an unreviewed change
would also invalidate the evidence.

Stance (from reviewing real runs): cite or it didn't happen; a finding without an
oracle is an opinion; a report without coverage is a list, not an assessment.

`SKILL_DIR` = the folder this file is in. Every script prints JSON; read `ok`, `error`, `next`.

## Section index: read each file when its step comes up, not from memory

| Step | Read |
|---|---|
| 2. Plan | `references/test-planning.md` |
| 4. Automated sweep | `references/probes.md` |
| 5. Explore: accessibility / performance / security | `references/accessibility.md`, `references/performance.md`, `references/security-safe.md` |
| 6. Before logging any bug | `references/oracles-and-confidence.md` |
| 7. Screenshots | `references/capture.md` |
| 8. Deck, incl. SharePoint decks | `references/deck.md` |

Outputs, all keyed by bug code, in `<root>/qa-lens/`: `qa-lens.json` (source of truth,
written by the scripts), `qa-lens.md` (report: summary, coverage, details, appendix),
`images/<CODE>.png`, `specs/<CODE>.json`, `probes/*.json`, `qa-lens-YYYY-MM-DD.pptx`.

## 0. Setup (once per machine)

`python -m pip install -r "$SKILL_DIR/requirements.txt"`. On Windows set `PYTHONUTF8=1`
before running or writing any Python that reads the JSON files (the default codepage
crashes on Thai text), and put long Thai scripts in a file rather than a shell heredoc.
Write browser scripts to a file with raw strings (`r"""..."""`) so `\n` in JavaScript
survives. If there is no `qa-lens.config.json`, defaults apply; create one (see
`config.example.json`) when the user wants staging hosts, other viewports or English output.
Coverage areas are numbered `AR1…`, so they never clash with Accessibility bugs (`A1…`).
`qa_lens.py add` prints the assigned code as `"id"`; a capture annotation without `code`
gets the `--id` code. Screenshots and probes drive
the installed Microsoft Edge (`--channel msedge`); use `--channel chrome` if Edge is missing.

**Updating the skill itself** ("update qa-lens", "อัปเดต skill"): the `/qa-lens-update`
command does this. Without it, run
`powershell -NoProfile -ExecutionPolicy Bypass -File "$SKILL_DIR/install.ps1"` on Windows or
`bash "$SKILL_DIR/install.sh"` elsewhere, and report the version change it prints. If it
stops because files in the skill were edited, show the list and ask before `-Force`/`--force`.

### Command cheat sheet (all take `--root <root>`)

| Do | Command |
|---|---|
| Start / reuse today's run | `qa_lens.py init --base-url <url> [--new-run]` |
| Plan areas / mark outcome | `plan --json plan.json` · `cover --id AR3 --status Tested [--bugs F1] [--set-bugs F1 F2] [--note why]` |
| Log / change a bug | `add --json bug.json` · `update --id F1 --status Fixed --note ... [--confidence 8] [--oracle "..."] [--add-url <url>]` |
| Bugs from before v1.3 | `check` lists `bugs_without_confidence/oracle`: backfill each with `update --confidence N --oracle "..."` |
| Sweep / capture / deck | `probe.py` · `capture.py --id F1 [--spec s.json]` · `build_pptx.py [--update deck.pptx]` |
| Verify | `render` then `check` |

## 1. Target and run

Find what to test and where it runs. For a local project start its dev server in the
background. Then `python "$SKILL_DIR/scripts/qa_lens.py" init --base-url <url> [--root <dir>] [--env local]`.
Root: `--root`, else a folder named or ending in `workspace` (current or one child; if
several match, ask), else the git root, else the current folder. Tell the user which.
`<root>/qa-lens.config.json` (template `config.example.json`) supplies allowed hosts,
login steps, viewports and language.

**Safety, always**: test only localhost/`*.localhost`/`*.test`/`file://` or hosts in
`allowed_hosts` (ask before anything that looks like production); ask in chat before any
click that creates, changes, sends or deletes data; never type or store passwords (the
user signs in, see `references/capture.md`); use obvious test values (`QA Test 001`).

## 2. Plan (read `references/test-planning.md`)

Gather the sources (spec, PRD, README, routes, branch diff), list 8–20 coverage areas
across SFDIPOT with a risk each, and record them with `qa_lens.py plan`. Tell the user the
plan in a few lines (areas, High-risk ones first, what you already expect to skip).

## 3. Code recon

A bounded pass (≈10–20 reads) over the High-risk areas: route → file map, validation and
limits, states the UI promises (loading, empty, error, disabled, selected), and defects
visible in code alone. Note what the code *promises*; the browser checks whether the page
*keeps* it.

## 4. Automated sweep (read `references/probes.md`)

`probe.py` on every page in the plan × every viewport. Treat its output as candidates;
verify before logging. Note dismissed candidates and why.

## 5. Explore by hand

Use any browser tool the session has. Go area by area, High risk first, using the test
design techniques in the planning reference (boundaries, states, error guessing). Cover
the manual accessibility, performance and security checks in their references for the key
pages. Look as a designer too: alignment, spacing, truncation, untranslated text,
interaction states. Record each area's outcome with `qa_lens.py cover` as you finish it.

## 6. Log each bug (read `references/oracles-and-confidence.md` first)

Pass the pre-log gate (reproduced twice, "works as designed" ruled out, evidence quoted).

| Severity | Meaning |
|---|---|
| **Critical** | Crash, data loss, security hole, or the main flow is impossible |
| **High** | A feature works wrongly with no reasonable workaround |
| **Medium** | Wrong state or confusing UX with a workaround |
| **Low** | Cosmetic: color, spacing, alignment, copy |
| **Suggestion** | An improvement idea, not a defect |

Categories → code prefix: `F` Functional · `U` UI · `A` Accessibility · `P` Performance ·
`S` Security · `C` Content · `I` Improvement (Suggestions). Codes are assigned by the
script, never reused, and continue across runs. Same defect on another page →
`update --id <CODE> --add-url <url>`, not a new code.

```bash
python "$SKILL_DIR/scripts/qa_lens.py" add --root <root> --json bug.json
```

Fields (example `templates/bug.example.json`): `category, severity, title (< 70 chars),
page, url, steps[], expected, actual, code_location (path:line), suggested_fix,
environment, notes`, plus **`confidence` (1–10, required)**, **`oracle` (why it is a bug,
required except Suggestions)** and `area` (the coverage area id). Prose in the report
language (default Thai). Confidence below 5 goes to the appendix, not the deck.

## 7. Screenshot each bug (read `references/capture.md`)

`capture.py --id <CODE> --spec cap.json` → `images/<CODE>.png`. Look at every image.

## 8. Report, deck, check (read `references/deck.md`)

```bash
python "$SKILL_DIR/scripts/qa_lens.py" render --root <root>
python "$SKILL_DIR/scripts/build_pptx.py" --root <root>            # or --update <deck.pptx>
python "$SKILL_DIR/scripts/qa_lens.py" check --root <root>
```

Fix whatever `check` reports: missing images or sections, areas still `Planned`, bugs
without confidence or oracle, SFDIPOT elements absent from the plan.

## 9. Retest

`init`, then for each Open/Retest bug `capture.py --root <root> --id <CODE>` (replays
`specs/<CODE>.json`) and look. Fixed → `update --id <CODE> --status Fixed --note "fixed in <run>"`;
still broken → keep it Open. Update the coverage areas you re-ran. Render, deck, check.

## 10. Finish

Reply with: where the output is, open bugs by severity, the top 3 (code + one line),
**coverage: tested X of Y areas and what was not tested and why**, and anything that
needs the user (sign-in, a staging URL, approval for a data-changing step). Mention that
`qa-lens/` was written inside the project and not committed.
