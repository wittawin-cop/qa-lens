---
name: qa-lens-update
description: Update the qa-lens skill to the latest version from GitHub and report what changed. Run it when the user types /qa-lens-update or asks to update / upgrade qa-lens ("อัปเดต qa-lens").
disable-model-invocation: true
---

# Update qa-lens

This command is installed and refreshed by qa-lens's installer. The qa-lens skill lives
in the folder **next to this one**: `<this skill's folder>/../qa-lens`.

1. Work out `QA_LENS_DIR` = that sibling folder. If it does not exist, qa-lens is not
   installed yet: tell the user and give them the install command from step 4.
2. Run the installer that ships with the installed copy:
   - Windows:
     `powershell -NoProfile -ExecutionPolicy Bypass -File "<QA_LENS_DIR>\install.ps1"`
     (`-ExecutionPolicy Bypass` applies to this one process only, so a machine whose policy
     blocks local scripts can still run it; it changes no setting)
   - macOS / Linux: `bash "<QA_LENS_DIR>/install.sh"`
3. Read its output and tell the user, briefly:
   - the version change (`Updated from v1.1.0` … `qa-lens v1.2.0 is ready`) or "already up to date"
   - the commit lines it listed under "Updating", as a short "what's new"
   - that they must **start a new Claude Code session** to load the new version
4. If the folder is not a git clone yet (an older hand-copied install), the installer moves
   it to `~/.claude/skill-backups/` and clones a fresh copy; say where the backup went.
   If there is no installer in the folder at all (very old copy), use the web installer:
   - Windows: `irm https://raw.githubusercontent.com/wittawin-cop/qa-lens/main/install.ps1 | iex`
   - macOS / Linux: `curl -fsSL https://raw.githubusercontent.com/wittawin-cop/qa-lens/main/install.sh | bash`
5. If it stops with "You changed these files in the skill", show the user that list and
   ask whether to keep going. Only on a yes, rerun with `-Force` (Windows) or `--force`
   (bash): it stashes their edits, and `git -C "<QA_LENS_DIR>" stash pop` brings them back.
   Never delete or reset their edits any other way.
6. If git or Python is missing, or the network fails, report the installer's message as is
   and stop; do not try other download methods.
