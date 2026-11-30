# Changelog

Each release bumps `VERSION`; the installer prints the old and new version when it updates.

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
