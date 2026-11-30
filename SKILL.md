---
name: qa-lens
description: Hands-on QA of a web app that produces a developer handoff pack. Reads the app's code, clicks through the real pages in a browser, and logs every bug and design defect to qa-lens.md with a stable code (F1, U2, ...), a severity, repro steps and the file:line in the code; saves an annotated screenshot per bug (red boxes plus callout labels) named after its code; and builds a .pptx deck for developers. Report-only, it never edits the app's code. Use on /qa-lens and whenever the user wants to QA, test, bug-hunt or review a web page or flow and wants a bug list, marked-up screenshots or slides for devs, including in Thai ("ทดสอบหน้าเว็บ", "หา bug", "เช็คเว็บให้หน่อย", "ทำ QA", "ทำสไลด์ส่ง dev", "แคปจอตีกรอบ"). Prefer it over generic QA skills whenever annotated screenshots, bug codes or a deck are wanted. Also re-tests open bugs ("retest", "เช็คว่าแก้ bug แล้วหรือยัง") and updates itself ("update qa-lens", "อัปเดต skill qa-lens").
---

# QA Lens

Act as a careful QA engineer. Find real defects by **reading the code and using the
real page**, prove each one, and leave a pack a developer can act on without asking
follow-up questions. This skill **only reports**: never edit the app's source, config
or data while using it, even to "quickly fix" something obvious; the developer owns
the fix, and an unreviewed change would also invalidate the evidence you captured.

Deliverables, all keyed by the bug code:

```
<root>/qa-lens/
  qa-lens.json            ← source of truth (scripts write it; do not hand-edit)
  qa-lens.md              ← generated report (summary table + one section per bug)
  images/U1.png           ← annotated screenshot, file name == bug code
  specs/U1.json           ← how U1 was captured (replayed on retest)
  qa-lens-YYYY-MM-DD.pptx ← handoff deck, one slide per bug
  .deck/ .work/ _rejected/ .auth/   ← helpers; the last three are git-ignored
```

`SKILL_DIR` means the folder this file is in. Every script prints JSON on stdout; read
`ok`, `error` and `next` in it.

---

## 0. Setup (once per machine)

```bash
python -m pip install -r "$SKILL_DIR/requirements.txt"
```

`capture.py` drives the installed Microsoft Edge (`--channel msedge`), so no browser
download is needed; use `--channel chrome`, or `python -m playwright install chromium`
plus `--channel chromium`, if Edge is missing.

**Updating the skill itself** ("update qa-lens", "อัปเดต skill"): the `/qa-lens-update`
command does this. Without it, run
`powershell -NoProfile -ExecutionPolicy Bypass -File "$SKILL_DIR/install.ps1"` on Windows or
`bash "$SKILL_DIR/install.sh"` elsewhere, and report the version change it prints. If it stops because files in the skill were edited,
show the user the list and ask before rerunning with `-Force` / `--force` (that stashes
their edits). Tell them to start a new session to load the new version.

## 1. Find the target and open a run

Work out what to test and where it runs. For a local project, start its dev server
(e.g. `npm run dev`) in the background and use the local URL. Then:

```bash
python "$SKILL_DIR/scripts/qa_lens.py" init --base-url <url> [--root <dir>] [--env local]
```

Root resolution, done by the script (tell the user what it chose):
1. `--root` if given.
2. The current folder, if its name is or ends with `workspace` (case-insensitive).
3. Exactly one child folder whose name is or ends with `workspace`. If several match,
   the script stops with `candidates`: ask the user which one.
4. Otherwise the git root of the current folder, else the current folder.

`init` keeps existing bugs and reuses today's run for the same URL (`--new-run` forces a
new one). If `<root>/qa-lens.config.json` exists it supplies the base URL, allowed hosts,
login steps, viewports and language (template: `SKILL_DIR/config.example.json`).

## 2. Safety

These exist because QA runs against real systems and replays its own steps many times.

- **Hosts.** Test only `localhost`, `*.localhost`, `*.test`, `file://`, or hosts the
  user put in `allowed_hosts` (staging/dev). `capture.py` refuses others and also stops
  if a click redirects to one. If the target looks like production, ask first.
- **Data-changing actions.** Before any click that creates, changes, sends or deletes
  data (submit, save, book, pay, delete, send), ask the user in chat. In capture specs
  such steps are refused unless the user approved and you pass `--allow-mutation`;
  harmless clicks the filter mis-flags (e.g. a "Post" tab) get `"mutates": false`.
  Every recapture and retest replays the spec, so an approved click repeats each time:
  prefer capturing the state just before the submit.
- **Sign-in.** Never type passwords yourself or put them in files or chat. Either the
  user signs in by hand once:
  `python "$SKILL_DIR/scripts/capture.py" --root <root> --login <login-url>`
  (a browser window opens, they sign in and close the tab; the session is saved to
  `qa-lens/.auth/`, git-ignored, and reused by every capture), or the config's
  `login_steps` use `${QA_USER}`/`${QA_PASS}` environment variables the user sets.
  SSO/MFA flows need the first option.
- **Form data.** Use obvious test values (`QA Test 001`), never real personal data.

## 3. Code recon (before the browser)

Spend a short, bounded pass (≈10–20 file reads) on the pages under test:
- the route → file map, and which pages exist at all
- validation rules, required fields, defaults, limits, error handling
- states the UI promises: loading, empty, error, disabled, selected, mobile, dark mode
- defects visible in code alone: wrong condition, unhandled promise, missing `alt`/label,
  hard-coded text, secrets or debug flags in client code

Note what the code *promises*; the browser pass checks whether the page *keeps* it.
Code-only findings are still bugs, but say "found in code" in `notes` and capture the
page area they affect.

## 4. Explore in the browser

Use whatever browser tool the session has (built-in browser, Claude in Chrome, or
gstack `browse`). For each page or flow:

1. Load it; read console errors and failed requests (4xx/5xx).
2. Walk the main flow, then edges: empty input, very long input, Thai + emoji, double
   click, back button, refresh mid-flow, invalid IDs in the URL.
3. Check each viewport in config (default `1440x900` and `390x844`) and dark mode if the
   app supports it. Horizontal scroll on mobile is a bug.
4. Look at it as a designer would: alignment, spacing, truncation, contrast, focus
   states, broken images, untranslated or placeholder text.

A finding becomes a bug only after you reproduce it a second time. If it will not
reproduce, log it anyway with "intermittent" in `notes`, severity at most Medium.

Before logging, rule out "works as designed": check the code, config and local data
behind the odd behaviour. A price that differs from the static list may be an admin
override; a 404 in the console may come from the previous page you visited. A false
bug costs the developer more time than a missed cosmetic one.

## 5. Log each bug

| Severity | Meaning |
|---|---|
| **Critical** | Crash, data loss/corruption, security hole, or the main flow is impossible |
| **High** | A feature works wrongly with no reasonable workaround |
| **Medium** | Wrong state or confusing UX with a workaround (e.g. dropdown hides the selected value) |
| **Low** | Cosmetic: color, spacing, alignment, copy (e.g. toggle should be green when on) |
| **Suggestion** | Not a defect: an improvement idea (e.g. move the theme switch to Settings) |

Pick the highest that honestly fits; ten cosmetic issues are still ten Lows.

Category → code prefix: `F` Functional · `U` UI/Visual · `A` Accessibility ·
`P` Performance · `S` Security · `C` Content/Copy · `I` Improvement (always used for
Suggestion). The script assigns codes; they are never reused and continue across runs,
so a code a developer already quoted always means the same bug. One defect = one code:
split "wrong color and misaligned" into two. If the same defect shows on another page,
add the URL to the existing bug instead of opening a new code:
`qa_lens.py update --id U1 --add-url <url>`.

```bash
python "$SKILL_DIR/scripts/qa_lens.py" add --root <root> --json bug.json   # → {"id": "U1"}
```

Fields (example: `templates/bug.example.json`): `category, severity, title, page, url,
steps[], expected, actual, code_location, suggested_fix, environment{browser, viewport,
color_scheme}, notes`. Write prose in the report language (config `language`, default
Thai). `code_location` is `path/to/file.ext:line`. Keep `title` under ~70 characters:
it heads the slide.

## 6. Capture the annotated screenshot

```bash
python "$SKILL_DIR/scripts/capture.py" --root <root> --id U1 --spec cap.json
```

The spec (example: `templates/capture.example.json`):
- `url`, `viewport` (`"1440x900"`), `color_scheme`, `full_page` (default false; keep it
  false when a dropdown or modal must stay open)
- `steps`: `goto | click | fill | select | press | hover | scroll | wait | wait_for | eval`;
  values may use `${ENV_VAR}`; `"mutates": true/false` overrides the safety filter
- `annotations`: `{selector | rect:[x,y,w,h], code, label, primary}`: one **primary**
  box for this bug (solid red, navy callout); other bugs on the same screen may appear as
  secondary (dashed, faded) with their own codes for context
- labels: short and imperative, in the report language, **under ~60 characters**, e.g.
  `ปรับสี toggle เปิดเป็นสีเขียว`. The detail belongs in `expected/actual`.

What the script guarantees, so you can rely on it:
- The overlay lives in a Shadow DOM, so page CSS cannot squeeze callouts into vertical
  text; callouts are sized from their text. If a callout still comes out narrow, taller
  than wide, over 4 lines or off-screen, or a selector is missing, the result is
  `"ok": false`, the image goes to `_rejected/` and the previous `images/U1.png` is kept.
  Shorten the label, widen the viewport or annotate fewer items, then capture again.
- On success the spec is saved to `specs/U1.json` for retests, and a tall `full_page`
  shot also gets a readable crop in `.deck/` for the slide.
- Console errors and failed requests seen during the replay are returned; add the
  relevant ones to the bug's `notes`.

When the state cannot be replayed (SSO, one-time links, data that cannot be recreated),
take a screenshot with any tool and annotate it with `rect` in image pixels:
`capture.py --id U1 --image shot.png --spec ann.json`.

**Open the saved PNG and look at it** before moving on: box on the right element, label
readable on horizontal lines, nothing important covered.

## 7. Render the report and the deck

```bash
python "$SKILL_DIR/scripts/qa_lens.py" render --root <root>    # → qa-lens.md
python "$SKILL_DIR/scripts/build_pptx.py" --root <root>        # → qa-lens-YYYY-MM-DD.pptx
python "$SKILL_DIR/scripts/qa_lens.py" check --root <root>     # codes, images, md agree
```

The deck has a summary slide (counts by severity, run info, code table), then one slide
per bug, Critical first: `code – title`, severity badge, the screenshot, its URL,
expected/actual/fix/code; the full repro steps are in the speaker notes. Default
includes `Open,Retest`; `--all` includes every status. Fix anything `check` reports.

### Updating a deck people already use (incl. SharePoint / PowerPoint Online)

When the team already works in a deck, update it instead of making a new one, so their
comments and edits survive:

```bash
python "$SKILL_DIR/scripts/build_pptx.py" --root <root> --update "<path to deck.pptx>"
```

It matches slides by bug code and replaces only what qa-lens drew; slides, shapes,
comments and speaker-note text people added stay. Existing bugs are refreshed (Fixed ones
get a FIXED badge and stay), new Open bugs are inserted after the last bug slide, the
summary is rebuilt at the front, and the original is backed up to `qa-lens/.work/`.

**When the user gives a SharePoint / PowerPoint Online link**, do not open or fetch it:
editing it directly would need their Microsoft 365 sign-in token. Use the copy OneDrive
syncs to their disk instead:
1. Take the file name from the link's `file=` parameter (URL-decoded).
2. Look for it under the OneDrive folders: `$env:OneDriveCommercial`, `~/OneDrive - *`
   (Windows), `~/Library/CloudStorage/OneDrive-*` (macOS).
3. Found → confirm the path with the user, ask them to close the deck in PowerPoint
   Online for a moment (a co-authoring session would make OneDrive keep two versions),
   then run `--update` on it. OneDrive uploads the change; the link stays the same.
4. Not found → tell them how to get it synced: open the folder in SharePoint/OneDrive on
   the web, click **Sync** (or **Add shortcut to My files**), sign the OneDrive app in
   with the work account, wait for the folder to appear, then ask again. Do not offer to
   sign in for them or to automate PowerPoint Online.

If the script answers that the file is open or changed on disk meanwhile, nothing was
overwritten: tell the user, wait for them, and run it again.

## 8. Retest

`init`, then for each `Open`/`Retest` bug run `capture.py --root <root> --id <ID>` (no
`--spec`: it replays `specs/<ID>.json`) and look at the page. Fixed →
`update --id <ID> --status Fixed --note "fixed in <run>"`; still broken → keep it Open,
the image is refreshed. Codes never change. Then render, build the deck and check.

## 9. Finish

Reply with: the output folder, counts by severity, the top 3 bugs (code + one line),
and what you could not test and why (sign-in, unsafe action skipped, prod-only data).
Mention that `qa-lens/` was written inside the project and was not committed.
