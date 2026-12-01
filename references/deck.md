# The handoff deck: build_pptx.py

```bash
python "$SKILL_DIR/scripts/build_pptx.py" --root <root>                 # new deck
python "$SKILL_DIR/scripts/build_pptx.py" --root <root> --update <pptx>  # update a deck in use
```

New deck: summary slide (open bugs by severity, run, code table) → **Coverage** slide
(what was and was not tested) → one slide per bug, Critical first: `code – title`,
severity badge (and FIXED/RETEST badge), screenshot, URL, why it is a bug, expected,
actual, fix, code location; repro steps and everything else in the speaker notes.
Default includes `Open,Retest`; `--all` every status. Low-confidence observations (< 5)
and md-only bugs (Low in Accessibility, Content, Performance, Security) never go into the
deck; they stay in qa-lens.md. A bug with no screenshot but text evidence gets a dark
evidence box (its curl and `evidence`, already masked) where the image would be.

## Updating a deck people already use (incl. SharePoint / PowerPoint Online)

`--update` matches slides by bug code and replaces only what qa-lens drew; slides, shapes,
comments and speaker-note text people added stay. Existing bugs are refreshed (Fixed ones
get a FIXED badge and stay), new bugs are inserted after the last bug slide, summary and
coverage are rebuilt at the front, and the original is backed up to `qa-lens/.work/`.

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
