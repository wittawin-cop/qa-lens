# qa-lens

A Claude Code skill for hands-on web QA that ends in a developer handoff pack.
Claude reads the app's code, uses the real pages in a browser, and for every defect writes:

- a row and a detail section in **`qa-lens.md`**, with a stable code (`F1`, `U2`, `C1`, …), a severity, repro steps and the `file:line` in the code
- an **annotated screenshot** `images/<CODE>.png` (red boxes and callout labels, Thai-safe)
- a slide in **`qa-lens-YYYY-MM-DD.pptx`**, with the repro steps in the speaker notes

It only reports: it never edits the app under test.

![example](examples/demo-output/images/U1.png)

## Install and update (same command)

Windows (PowerShell):

```powershell
irm https://raw.githubusercontent.com/wittawin-cop/qa-lens/main/install.ps1 | iex
```

macOS / Linux:

```bash
curl -fsSL https://raw.githubusercontent.com/wittawin-cop/qa-lens/main/install.sh | bash
```

Run it again any time to update. It clones into `~/.claude/skills/qa-lens` the first time,
then fast-forwards to the latest `main`, prints the commits it pulled and the version change,
and reinstalls the Python packages. Start a new Claude Code session afterwards.

Once installed, update from inside Claude Code with **`/qa-lens-update`**
(or just ask: "update qa-lens" / "อัปเดต skill qa-lens").

- **Already installed:** `& "$HOME\.claude\skills\qa-lens\install.ps1"` or `bash ~/.claude/skills/qa-lens/install.sh`
- **You edited the skill:** the update stops and lists your files. Add `-Force` / `--force` to stash them
  first; get them back with `git -C ~/.claude/skills/qa-lens stash pop`.
  From the web: `& ([scriptblock]::Create((irm https://raw.githubusercontent.com/wittawin-cop/qa-lens/main/install.ps1))) -Force`
- **Copied the folder by hand earlier:** that copy is moved to `~/.claude/skill-backups/` and replaced by a git clone.
- **Plain git also works:** `git -C ~/.claude/skills/qa-lens pull --ff-only`

Screenshots are taken with the installed Microsoft Edge through Playwright (`--channel msedge`),
so no browser download is needed. Then ask Claude Code: `/qa-lens` or "QA หน้านี้ให้หน่อย แล้วทำสไลด์ส่ง dev".

## Releasing an update (maintainers)

1. Change the skill, bump `VERSION` (e.g. `1.1.0` → `1.2.0`) and add a `CHANGELOG.md` entry.
2. Commit and push to `main`. Users get it on their next run of the install command.

## Output

```
<project or *workspace folder>/qa-lens/
  qa-lens.md  qa-lens.json  images/<CODE>.png  specs/<CODE>.json  qa-lens-YYYY-MM-DD.pptx
```

Codes: `F` Functional · `U` UI · `A` Accessibility · `P` Performance · `S` Security · `C` Content · `I` Improvement.
Severity: Critical · High · Medium · Low · Suggestion.

## Update a deck the team already uses (SharePoint)

```bash
python ~/.claude/skills/qa-lens/scripts/build_pptx.py --root <project> --update "<deck.pptx>"
```

Slides are matched by bug code and only what qa-lens drew is replaced: people's slides,
shapes, comments and notes stay; fixed bugs get a FIXED badge; new bugs are added.
For a deck on SharePoint, sync its folder with OneDrive (**Sync** or **Add shortcut to My
files**) and point `--update` at the local file; OneDrive uploads the change and the
PowerPoint Online link keeps working. Close the deck in PowerPoint Online while it runs.

## Safety built in

- Only `localhost`, `*.localhost`, `*.test`, or hosts you list in `qa-lens.config.json` (`allowed_hosts`); redirects elsewhere stop the run.
- Clicks that look like they change data (submit, book, pay, delete, send…) are refused unless you approve them (`--allow-mutation`).
- Sign-in is done by you in a visible browser (`capture.py --login <url>`); the session is stored git-ignored in `qa-lens/.auth/`. Passwords never go into files.
- A capture whose callouts would be squeezed, off-screen or overlapping is rejected and never overwrites the previous good image.

## Layout

| Path | What |
|---|---|
| `SKILL.md` | The workflow Claude follows |
| `install.ps1`, `install.sh` | Install and update |
| `extras/qa-lens-update.md` | The `/qa-lens-update` command (the installer puts it next to the skill) |
| `VERSION`, `CHANGELOG.md` | Release number and notes |
| `scripts/qa_lens.py` | `init`, `add`, `update`, `render`, `check` |
| `scripts/capture.py` | Replay steps, annotate, save `images/<CODE>.png`; `--login`, `--image` modes |
| `scripts/annotate.js` | The overlay (Shadow DOM, avoids covering page text) |
| `scripts/build_pptx.py` | The handoff deck |
| `templates/` | Report templates and example JSON |
| `examples/` | A demo report, deck and overlay stress tests |
