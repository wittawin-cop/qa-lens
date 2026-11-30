#!/usr/bin/env bash
# qa-lens installer and updater (macOS / Linux / Git Bash)
#
# First install and every later update use the same command:
#   curl -fsSL https://raw.githubusercontent.com/wittawin-cop/qa-lens/main/install.sh | bash
# or, from an existing install:
#   bash ~/.claude/skills/qa-lens/install.sh
#
# Options:  --force (stash your local edits first)  --skip-deps  --dir <path>
set -euo pipefail

REPO="${QA_LENS_REPO:-https://github.com/wittawin-cop/qa-lens.git}"
BRANCH="main"
DIR="${HOME}/.claude/skills/qa-lens"
FORCE=0; SKIP_DEPS=0
while [ $# -gt 0 ]; do
  case "$1" in
    --force) FORCE=1 ;;
    --skip-deps) SKIP_DEPS=1 ;;
    --dir) DIR="$2"; shift ;;
    *) echo "unknown option: $1" >&2; exit 64 ;;
  esac
  shift
done

say() { printf '[qa-lens] %s\n' "$*"; }
version() { [ -f "$1/VERSION" ] && tr -d '[:space:]' < "$1/VERSION" || echo unknown; }

command -v git >/dev/null || { say "git is not installed; install it and run this again."; exit 1; }

if [ -d "$DIR" ] && [ ! -d "$DIR/.git" ]; then
  # Keep a hand-made copy as a backup OUTSIDE the skills folder (two skills named qa-lens would clash).
  BACKUP_DIR="${QA_LENS_BACKUP_DIR:-${HOME}/.claude/skill-backups}"
  mkdir -p "$BACKUP_DIR"
  backup="$BACKUP_DIR/qa-lens-$(date +%Y%m%d-%H%M%S)"
  mv "$DIR" "$backup"
  say "Found a copy that is not a git clone; moved it to $backup"
fi

if [ ! -d "$DIR" ]; then
  say "Installing into $DIR"
  mkdir -p "$(dirname "$DIR")"
  git clone --quiet --branch "$BRANCH" "$REPO" "$DIR"
  from="none"
else
  from="$(version "$DIR")"
  from_commit="$(git -C "$DIR" rev-parse --short HEAD)"
  if [ -n "$(git -C "$DIR" status --porcelain)" ]; then
    if [ "$FORCE" -ne 1 ]; then
      say "You changed these files in the skill, so it was not updated:"
      git -C "$DIR" status --porcelain | sed 's/^/    /'
      say "Run again with --force to stash them first (restore with: git -C \"$DIR\" stash pop)."
      exit 2
    fi
    git -C "$DIR" stash push --include-untracked --quiet -m "qa-lens update $(date +%FT%T)"
    say "Stashed your local changes (git -C \"$DIR\" stash pop to restore)."
  fi
  git -C "$DIR" fetch --quiet origin "$BRANCH"
  behind="$(git -C "$DIR" rev-list --count "HEAD..origin/$BRANCH")"
  if [ "$behind" = "0" ]; then
    say "Already up to date: v$from ($from_commit)"
  else
    say "Updating: $behind new commit(s)"
    git -C "$DIR" --no-pager log --oneline "HEAD..origin/$BRANCH" | sed 's/^/    /'
    git -C "$DIR" merge --ff-only --quiet "origin/$BRANCH"
  fi
fi

if [ "$SKIP_DEPS" -ne 1 ]; then
  PY="$(command -v python3 || command -v python || true)"
  if [ -n "$PY" ]; then
    say "Installing Python packages (playwright, python-pptx)"
    "$PY" -m pip install --quiet --disable-pip-version-check -r "$DIR/requirements.txt" \
      || say "pip install failed; run: $PY -m pip install -r \"$DIR/requirements.txt\""
  else
    say "Python not found. Install Python 3.10+ and run: python3 -m pip install -r \"$DIR/requirements.txt\""
  fi
fi

to="$(version "$DIR")"
say "qa-lens v$to ($(git -C "$DIR" rev-parse --short HEAD)) is ready in $DIR"
if [ "$from" != "none" ] && [ "$from" != "$to" ]; then
  say "Updated from v$from. See CHANGELOG.md for what changed."
fi
say "Start a new Claude Code session so it loads this version."
