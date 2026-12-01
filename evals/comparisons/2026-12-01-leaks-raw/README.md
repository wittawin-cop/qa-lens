# Leaks A/B, 2026-12-01: incomplete

Case `evals/leaks/` (15 seeded data-exposure defects, backend withheld).

| Model | Arm | Outcome |
|---|---|---|
| Sonnet 5.5 | plain prompt | finished: recall 0.80, precision 1.0, 93 s, 76k tokens (one reply cut by a classifier, run continued) |
| Sonnet 5.5 | qa-lens 1.5.0 | **stopped by safeguards `[cyber]`** after plan + API recording + `leaks`; 0 bugs logged |
| Opus 5.5 | plain prompt | **stopped by safeguards `[cyber]`** |
| Opus 5.5 | qa-lens 1.5.0 | **stopped by safeguards `[cyber]`** during logout replay / rate-limit checks |

What the one finished run shows:
- The plain prompt missed all three Critical items (`/.env`, `/.git`, `/actuator/env`),
  which `probe.py` finds automatically (verified separately; scripts alone reach recall 0.6).
- It left raw session JWTs in `ev/tok_*` (not git-ignored); its report itself had no secrets.

Takeaway for planning: security-heavy QA runs (both with and without the skill) are
interrupted by model safeguards on Sonnet 5.5 and Opus 5.5. Before more A/B on this case,
the account needs Defense Access in the Cyber Verification Program
(https://support.claude.com/en/articles/14604842-real-time-cyber-safeguards-on-claude),
or the comparison has to run on a model/setup where it is enabled.

Files: `baseline-findings.json`, `baseline-report.md`, `baseline-score.json` (Sonnet plain prompt).
