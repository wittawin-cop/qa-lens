# Automated sweep: probe.py

Run it once the plan exists, on every page in the plan, before exploring by hand. It
gives breadth (every page × every viewport × ~60 checks in seconds) so your manual time
goes to depth. Its output is **candidates**, never bugs.

```bash
python "$SKILL_DIR/scripts/probe.py" --root <root> \
  --url http://localhost:5180/ --url "http://localhost:5180/edit/?t=envelope" \
  [--pages urls.txt] [--viewports 1440x900,390x844] [--production-build] [--no-links]
```

- Read-only: it loads pages with GET and never clicks; links that act (logout, login,
  pay, delete, admin, auth) are skipped and redirects are not followed.
- Uses the saved sign-in (`qa-lens/.auth/state.json`) when present.
- On `localhost` / `*.test` it assumes a dev server: performance and security-header
  candidates get confidence ≤ 4 (appendix). Pass `--production-build` when the target is a
  production build (e.g. `npm run build && npm run preview`).
- Full detail is saved to `qa-lens/probes/<run>-<time>.json`; stdout lists the candidates.

## What each check means and how to confirm it

| Check | Confirm by | Typical bug |
|---|---|---|
| `axe:<rule>` | Look at the element (`selector`); for names/roles try keyboard + screen reader | A, Low (md only, no capture) |
| `tap-targets` | Measure the clickable area incl. wrappers; 24px spacing also passes | A, Low |
| `console-errors` | Reload twice; open the stack frame; does anything visibly fail? | F, Medium if user-visible |
| `failed-requests` | Is the asset optional? 5xx on load is almost always a bug | F, High (5xx) / Medium |
| `horizontal-scroll` | Swipe sideways at that viewport; find the widest element | U, Medium |
| `broken-images` | Open the image URL | U, Medium |
| `lcp`, `long-task`, `js-weight` | Re-measure 3× on a production build | P, by threshold |
| `cls` | Reload and watch what moves (often content inserted above, or images without size) | P, Medium if > 0.25 |
| `meta` | View source on the deployed page; check for server-side injection | C, Low |
| `broken-links` | Click it | F, Medium |
| `security-headers` | Check the production host config (`netlify.toml`, `_headers`, nginx) | S, Low–Medium |
| `cookie-flags` | Which cookie is the session? Is the site served over HTTPS? | S, Medium |
| `secrets-in-js` | Is the key real and live? Treat as Critical until proven dummy | S, Critical |
| `exposed-file` (`--security` only) | Open it once; never copy values. Secrets in it must be rotated | S, Critical–Low |
| `source-maps` | Only counts on a production build | S, Medium |
| `token-in-storage`, `jwt-claims` | Is it the session/refresh token? Decode the payload only | S, Medium |
| `sensitive-in-url` | Real token / e-mail, or a harmless id? | S, Medium |
| `cors` (`--security` only) | `curl -H 'Origin: https://evil.example' -i <api>` | S, High (credentials) / Low |
| `cache-private` | Does the response carry this user's data? | S, Low |

Security, performance and content candidates are text evidence: log them with
`repro_curl`/`evidence`, not a screenshot (see SKILL.md step 8).

## From candidate to bug

1. Confirm (table above) and reproduce; apply the gate in `oracles-and-confidence.md`.
2. Log it with the candidate's `oracle` (refine it) and your confidence.
3. Capture it when a person sees it on the page: the candidate's `selector` is usually a
   good annotation selector. Header/file/token findings take text evidence instead.
4. Dismissed candidates: note them in the coverage area's `--note` ("probe P04: OG tags
   injected server-side in prod, not a bug").
