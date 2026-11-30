# Changelog

Each release bumps `VERSION`; the installer prints the old and new version when it updates.

## 1.1.0 (2026-11-30)
- One command installs and updates: `install.ps1` (Windows) and `install.sh` (macOS/Linux).
  It backs up a hand-copied install outside the skills folder, refuses to overwrite your own
  edits unless `-Force`/`--force` (which stashes them), and reinstalls Python packages.

## 1.0.0 (2026-11-30)
- First release: report, annotated screenshots, handoff deck, retest from saved specs,
  user-driven sign-in, data-changing clicks blocked unless approved.
