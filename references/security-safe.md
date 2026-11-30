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

## Only with the user's go-ahead in chat, on test data you created

- **Server-side validation**: send the API the value the form would block (too long,
  wrong type, negative price) using the test account. Client-only validation is a bug.
- **Access control (IDOR)**: with two test accounts the user provides, check whether one
  can read the other's order/page by changing the ID. Never use real users' IDs.
- **Reflected input**: put a harmless marker such as `<i>qa-lens</i>` in a text field or
  URL parameter and see whether it renders as HTML. Do not use script payloads.

## Never

- Brute force, credential stuffing, fuzzing at volume, denial of service.
- Testing production, third-party services (payment, LINE, maps) or other people's data.
- Bypassing authentication or payment for real.
- Keeping, printing or committing any secret you find: report its location and that it
  must be rotated, with the value masked (first 4 characters at most).

Category `Security`; oracle names the standard (e.g. "OWASP ASVS V3 session cookies
HttpOnly"); severity Critical for exposed live secrets or broken access control.
