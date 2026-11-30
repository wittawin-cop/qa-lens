# qa-lens

A Claude Code skill for hands-on web QA that ends in a developer handoff pack.
Claude reads the app's code, uses the real pages in a browser, and for every defect writes:

- a row and a detail section in **`qa-lens.md`**, with a stable code (`F1`, `U2`, `C1`, …), a severity, repro steps and the `file:line` in the code
- an **annotated screenshot** `images/<CODE>.png` (red boxes and callout labels, Thai-safe)
- a slide in **`qa-lens-YYYY-MM-DD.pptx`**, with the repro steps in the speaker notes

It only reports: it never edits the app under test.

![example](examples/demo-output/images/U1.png)

## Install

```powershell
git clone https://github.com/wittawin-cop/qa-lens.git "$HOME\.claude\skills\qa-lens"
python -m pip install -r "$HOME\.claude\skills\qa-lens\requirements.txt"
```

Screenshots are taken with the installed Microsoft Edge through Playwright (`--channel msedge`),
so no browser download is needed. Then ask Claude Code: `/qa-lens` or "QA หน้านี้ให้หน่อย แล้วทำสไลด์ส่ง dev".

## Output

```
<project or *workspace folder>/qa-lens/
  qa-lens.md  qa-lens.json  images/<CODE>.png  specs/<CODE>.json  qa-lens-YYYY-MM-DD.pptx
```

Codes: `F` Functional · `U` UI · `A` Accessibility · `P` Performance · `S` Security · `C` Content · `I` Improvement.
Severity: Critical · High · Medium · Low · Suggestion.

## Safety built in

- Only `localhost`, `*.localhost`, `*.test`, or hosts you list in `qa-lens.config.json` (`allowed_hosts`); redirects elsewhere stop the run.
- Clicks that look like they change data (submit, book, pay, delete, send…) are refused unless you approve them (`--allow-mutation`).
- Sign-in is done by you in a visible browser (`capture.py --login <url>`); the session is stored git-ignored in `qa-lens/.auth/`. Passwords never go into files.
- A capture whose callouts would be squeezed, off-screen or overlapping is rejected and never overwrites the previous good image.

## Layout

| Path | What |
|---|---|
| `SKILL.md` | The workflow Claude follows |
| `scripts/qa_lens.py` | `init`, `add`, `update`, `render`, `check` |
| `scripts/capture.py` | Replay steps, annotate, save `images/<CODE>.png`; `--login`, `--image` modes |
| `scripts/annotate.js` | The overlay (Shadow DOM, avoids covering page text) |
| `scripts/build_pptx.py` | The handoff deck |
| `templates/` | Report templates and example JSON |
| `examples/` | A demo report, deck and overlay stress tests |
