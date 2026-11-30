# Changelog

Each release bumps `VERSION`; the installer prints the old and new version when it updates.

## 1.3.1 (2026-11-30)
- Found by running the installed skill on three real projects (This-love, Aniversary and
  the seeded shop): coverage areas are now `AR1…` (they clashed with Accessibility bugs
  `A1…`); `add` rejects an unknown `area`; `capture.py` can screenshot a URL that answers
  404/500, has an `upload` step for file inputs and explains the `"mutates": false` override;
  SKILL.md gets a command cheat sheet and notes for bugs logged before v1.3.

## 1.3.0 (2026-11-30): test like a senior QA
- **Test plan and coverage**: `qa_lens.py plan` records coverage areas across SFDIPOT with a
  risk each; `cover` marks each Tested / Partly tested / Not tested / Blocked with a reason.
  The report and the deck get a Coverage section; `check` fails while areas are unfinished.
- **Automated sweep** `probe.py`: every page × viewport for WCAG 2.2 AA (axe-core 4.10.2,
  vendored), tap targets, Core Web Vitals, console/network errors, broken links and images,
  horizontal scroll, meta/OG tags, security headers, cookie flags and secrets in client JS.
  Read-only; candidates are deduplicated across viewports and pages; dev-server numbers get
  low confidence.
- **Confidence and oracle** are required on every bug; findings below 5/10 go to an
  appendix and never into the deck. Each bug states why it is a bug.
- SKILL.md is now a short skeleton; details live in `references/` and are read when needed.
- **Evals**: `evals/finds-seeded-bugs` (a shop with 17 seeded defects, an answer key kept
  out of the run) and `evals/score.py` (optimal one-to-one matching) for recall/precision.
  Full run by an agent blind to the key: recall 0.88, precision 1.0, check clean, buggy-shop
  untouched. Probe alone: recall 0.53,
  precision 0.85.
- Fixes from the eval run: `cover --set-bugs` replaces a coverage area's bug list; a primary
  annotation without `code` is labelled with `--id`; Windows UTF-8 note in SKILL.md.
- README rewritten in Thai for everyday users.

## 1.2.0 (2026-11-30)
- `build_pptx.py --update <deck.pptx>`: update a deck the team already uses, e.g. one
  synced from SharePoint by OneDrive. Slides are matched by bug code; only qa-lens shapes
  and its speaker-note block are replaced, so people's slides, shapes, comments and notes
  stay. Fixed bugs get a FIXED badge, new bugs are added, the summary is rebuilt; the
  original is backed up and the save is refused if the file changed meanwhile.
  Works on decks made by 1.0/1.1 (matched by title and position).
- New `/qa-lens-update` command, installed next to the skill by the installer.
- The installer hands its post-install steps to the version it just pulled, so new steps
  run on the first update.
- `qa-lens.md` no longer embeds screenshots in the bug details (it made the file too
  heavy); each bug links to its image in a **Screenshot** row instead.
- Fix: decks could be saved with two `slide7.xml` entries after slides were added and
  removed (PowerPoint would offer to repair the file).

## 1.1.0 (2026-11-30)
- One command installs and updates: `install.ps1` (Windows) and `install.sh` (macOS/Linux).
  It backs up a hand-copied install outside the skills folder, refuses to overwrite your own
  edits unless `-Force`/`--force` (which stashes them), and reinstalls Python packages.

## 1.0.0 (2026-11-30)
- First release: report, annotated screenshots, handoff deck, retest from saved specs,
  user-driven sign-in, data-changing clicks blocked unless approved.
