# Security checks that are safe to run

qa-lens looks for security defects a careful tester can see. It is **not** a penetration
test: no attacks against systems, no load, nothing outside the allowed hosts. For a full
audit, suggest a dedicated security review.

## Always fine (read-only)

- Response headers and cookie flags (`probe.py` does this).
- Secrets in client JavaScript, HTML comments, source maps served in production.
- Sensitive data in URLs (tokens, emails, phone numbers in query strings) or in
  `localStorage` / `sessionStorage` (inspect with the browser tools).
- Error pages and API errors that leak stack traces, SQL, file paths or internal hosts.
- Mixed content (HTTP assets on an HTTPS page); forms posting over HTTP.
- What the code shows: authorization checks missing on API routes, secrets in the repo,
  user input placed into HTML without escaping (`innerHTML`, `dangerouslySetInnerHTML`).

## When the run may change data (sandbox, or staging approved this run)

`init` reports the mode. In those runs, on QA- data and test accounts, do the active
checks in `business-logic.md`: role matrix and IDOR (`apitest.py`), server-side
validation, harmless injection markers (`<i>QA-x</i>`, `{{7*7}}`, never scripts),
account enumeration and a small rate-limit check (≤ 20 requests). In a read-only run,
describe these as "Not tested" in coverage and say why.

## Never

- Brute force, credential stuffing, fuzzing at volume, denial of service.
- Testing production, third-party services (payment, LINE, maps) or other people's data.
- Bypassing authentication or payment for real.
- Keeping, printing or committing any secret you find: report its location and that it
  must be rotated, with the value masked (first 4 characters at most).

Category `Security`; oracle names the standard (e.g. "OWASP ASVS V3 session cookies
HttpOnly"); severity Critical for exposed live secrets or broken access control.
