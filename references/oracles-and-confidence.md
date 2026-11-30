# Oracles, confidence and the pre-log gate

Read this before logging any bug. A false bug costs a developer more than a missed
cosmetic one, and one wrong report teaches the team to ignore the rest.

## Oracle: how do you know it is wrong?

Every bug (except Suggestions) needs an `oracle`: the specific reason the behaviour is
wrong. Use the HICCUPPS heuristics and name the source:

| Oracle | Example wording for `oracle` |
|---|---|
| **H**istory | "Worked in R1; broken since this branch" |
| **I**mage (brand, design system) | "Design tokens: --success is green; toggle uses --primary" |
| **C**omparable products | "Every major booking app keeps the selected option highlighted" |
| **C**laims (spec, docs, copy) | "spec.md 3.1: search by name or template number" |
| **U**ser expectations | "A 'Next' button that does nothing gives the user no way forward" |
| **P**roduct (consistency) | "Other pages translate this label; this one stays Thai" |
| **P**urpose | "The page exists to take payment; the pay button is hidden on mobile" |
| **S**tatutes / standards | "WCAG 2.2 SC 1.4.3 contrast 4.5:1 (measured 4.36)" / "OWASP secure headers" |

If you cannot name an oracle, it is probably a Suggestion or a question for the user.

## Confidence (1–10)

| Score | Means | Goes to |
|---|---|---|
| 9–10 | Reproduced twice **and** the cause is located in code (`file:line` quoted) | report + deck |
| 7–8 | Reproduced twice; cause likely but not proven | report + deck |
| 5–6 | Seen once, or plausible but could be by design | report + deck, say what would confirm it |
| 1–4 | Suspicion, dev-only measurement, could not reproduce | **appendix only** (not in the deck) |

Do not inflate: confidence is about whether it is a real defect, severity is about how
bad it would be. A Critical with confidence 4 belongs in the appendix with a note to confirm.

## The pre-log gate (all must hold before `qa_lens.py add`)

1. **Reproduced a second time**, from a fresh load, in the same viewport and state.
2. **Rule out "works as designed"**: read the code/config/data behind it. Lessons from real runs:
   - a price that differs from the static list was an admin override in local data
   - console 404s came from the *previous* page, not the one under test
   - share-card (OG) tags were added by the server in production, not present on dev
   - performance and security headers on a dev server do not reflect production
3. **Quote the evidence**: the code line (`path:line` + the line), the console/network
   entry, the axe rule, or the measured value. "Seems slow" is not evidence.
4. **One defect per code**: if two things are wrong, log two bugs.
5. **Same defect elsewhere?** Add the URL to the existing bug (`update --add-url`).

Probe candidates (`probe.py`) arrive with a suggested confidence; keep it, raise it after
you reproduce and locate the cause, or dismiss the candidate in your notes with the reason.
