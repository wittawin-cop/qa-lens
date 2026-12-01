# Changelog

Each release bumps `VERSION`; the installer prints the old and new version when it updates.

## 1.5.0 (2026-12-01): security first, less screenshot noise
- **Evidence by kind.** Low findings in Accessibility, Content, Performance and Security are
  md only: no screenshot, no slide (`is_md_only`). axe findings (aria-label, contrast) are
  always Low. Header/file/token/API findings use **text evidence** (`repro_curl` +
  new `evidence` field) instead of a screenshot; the deck draws a dark evidence box for
  them instead of the "no image" placeholder. `add`/`update` mask secret-looking values
  (first 4 characters). `capture.py` spec `"mask": [...]` covers private data in images;
  password fields are always covered.
- **Leak checks.** `probe.py`: exposed files (`.env`, `.git`, actuator, SQL dumps, config
  with secrets, phpinfo, API docs), source maps, tokens in Web Storage, JWT without `exp`
  or with personal data, tokens/PII in URLs, CORS reflecting any origin, cacheable
  signed-in responses. `apitest.py leaks`: password hashes/tokens/OTP/ID numbers in
  responses, other users' e-mails, stack traces/SQL/paths. `check` requires a
  `kind: "security"` coverage area. Manual checklist adds mass assignment, error leaks,
  session end, open redirect, uploads.
- **Roles without passwords in chat.** `auth.py --manual --role R --login-url U --rank N`
  adds a role and lets the user sign in (SSO/OTP fine); a banner names the role and the
  window closes by itself once sign-in is detected. Roles whose `.env.qa` values are
  missing fall back to manual. `auth.py --check` now reopens each session's landing page
  and reports expired sessions. `capture.py --login` shares the same code.
- **Evals.** First A/B against a plain prompt (Sonnet 5.5), see
  `evals/comparisons/2026-12-01-sonnet-skill-vs-baseline.md`: same recall, the old cases
  are too easy to tell them apart. New case `evals/leaks/`: Leaky Notes, two tenants, 15
  seeded data-exposure defects, backend source withheld (behaviour only); the scripts
  alone reach recall 0.6, the rest needs the manual checks in `security-safe.md`.
- **Security mode is opt-in.** The leaks A/B runs were stopped by model safeguards
  (`[cyber]`) on Sonnet 5.5 and Opus 5.5, with and without the skill. Default runs now stay
  passive and code first: `probe.py` checks only what the page itself loaded (storage,
  JWT, URLs, source maps, caching from the page's own responses); the `.env`/`.git`/
  actuator wordlist and the CORS replay need `probe.py --security`; `send --repeat` is
  capped at 3 (20 with `--security`); extra-field, error-input, limiter, sign-out and
  redirect checks start from the code and one confirming request, and the active versions
  run only when the user asks for a security check (and are told about Defense Access).
  Wording moved from "abuse / attacker" to business rules.
- `add --json` masks secret-looking values in the input file itself after reading it, and SKILL.md says to keep bug JSON in `qa-lens/.work/` (git-ignored): a run left a raw `password_hash` in a helper file.
- **Fixes found by those runs.** Roles answer key (`check.?in` missed `checked_in`);
  `build_pptx.py` listed text-evidence bugs as missing images; `auth.py` checked the URL
  before a fetch-then-navigate sign-in finished (now polls 10 s); `probe.py` missed source
  maps on servers without HEAD and checked CORS/caching without the page's bearer token;
  `apitest.py matrix` failed when one role had no session; `leaks` repeated one endpoint
  per role.

## 1.4.1 (2026-12-01)
- `qa-lens.md` opens with a **Fix checklist**: one checkbox per bug. Whoever fixes a bug
  (a developer or an AI coding agent) ticks its box; the next render keeps the tick and
  moves the bug to Retest ("waiting for QA retest"). QA retest marks it verified (✅,
  struck through) or reopens it ("retest failed"); a reopened bug's old tick does not flip
  it back. Retest now checks the ticked bugs first.

## 1.4.0 (2026-11-30): roles, flows and attacker thinking
Prompted by a side-by-side with a manual run that found more serious bugs by logging in as
every role and changing real (test) data. qa-lens had confused "never edit code" with
"never touch data".
- **Mode by host**: localhost/`*.test` = sandbox (create and change QA- test data, call the
  API, every role); staging in `allowed_hosts` = one approval per run (`init --approve-staging`);
  anything else = read-only. Code is never edited in any mode. `capture.py` follows the mode.
- **Roles**: `roles` in `qa-lens.config.json` with `rank`, credentials from `.env.qa`
  (`templates/env.qa.example`); `auth.py` signs every role in and keeps one session each;
  `capture.py` / `probe.py` take `--role`.
- **`apitest.py`**: `record` the app's API while using it, `matrix` replays every request
  as every other role and anonymously (data-aware comparison), `idor` probes neighbouring
  ids, `send` for validation/injection/enumeration/rate-limit checks. Candidates carry a curl
  repro with the session as a placeholder.
- **References**: `business-logic.md` (role matrix, state-machine abuse, inputs, accounts)
  and `side-effects.md` (server logs, read-only database, email catchers, scheduled jobs).
  Plans need `kind: "flow"` and `kind: "authz"` areas; `check` enforces it. Flows and
  permissions come before a11y/UI.
- Bugs can carry `role` and `repro_curl` (shown in the report); API-only bugs may use the
  curl instead of a screenshot. A **Test data created** ledger (`qa_lens.py data`, filled
  automatically by data-changing API calls) lists everything the run made.
- **Eval** `evals/roles-and-flows`: Mini Booking, 4 roles, 11 seeded access-control,
  state-machine and validation bugs.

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
