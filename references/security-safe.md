# Security and data-exposure checks

qa-lens checks that the product keeps its own rules about data: who sees what, what leaves
the server, what the browser keeps. It is **not** a penetration test: no attacks, no load,
nothing outside the allowed hosts. For a full audit, suggest a dedicated security review.

There are two levels. **Default** runs in every QA run. **Security mode** adds requests the
app itself never makes, and runs only when the user asks for a security check.

## Default (every run): passive, code first

Look only at what the product already does, and read the code where there is any.

| Tool | Finds | Typical severity |
|---|---|---|
| `apitest.py leaks` | fields like `password_hash`, `token`, `otp`, `citizen_id` in responses the app already received; other users' e-mails; stack traces, SQL, server paths | High / Medium |
| `apitest.py matrix`, `idor` | a lower role or another tenant getting the same data | High–Critical |
| `probe.py` `token-in-storage`, `jwt-claims` | session tokens in localStorage/sessionStorage; JWT without `exp` or with personal data | Medium |
| `probe.py` `sensitive-in-url` | token / e-mail / phone in a URL | Medium |
| `probe.py` `source-maps` | `.map` files the page's own scripts point to | Medium on prod |
| `probe.py` `cache-private` | signed-in API responses without `no-store` | Low |
| `probe.py` `secrets-in-js`, `cookie-flags`, `security-headers` | keys in the page's JS, session cookie flags, headers | Critical / Medium / Low |

Run `probe.py --role <r>` per role and `apitest.py leaks` after recording each role's flows.
Pass `--production-build` when the spec or the user says the build is production.

**Code first.** With source, read before sending: authorization per route, which fields an
update handler accepts (allow-list vs `Object.assign(user, body)` / `**data`), what error
handlers return, whether logout revokes the session, where the sign-in limiter is, how a
`next=` / `redirect=` parameter is validated, where secrets live (`.env` committed? served
from the web root?). Then confirm a defect with **one ordinary request** as a QA account
(`send`), not a series of probes. A defect proven in code plus one request is a 9–10.

Also by hand, read-only:
- Sign in through the UI once and read the URL bar and history (`?token=`).
- Error pages and API errors the app shows in normal use.
- Mixed content (HTTP assets on an HTTPS page); forms posting over HTTP.

## Security mode (opt-in)

Use it **only when the user asks for a security / vulnerability check**. Before starting,
tell them in one line: these checks look like an attack to automated model safeguards and
may be interrupted; an account with Defense Access in Anthropic's Cyber Verification
Program avoids that. Run it in sandbox (or approved staging) only, on QA accounts.

| Check | How |
|---|---|
| Internal files served | `probe.py --security` (`.env`, `.git`, `actuator`, dumps, config, API docs) |
| CORS | `probe.py --security` replays the page's APIs with a foreign Origin |
| Endpoints the client never calls | `send` each endpoint from the spec / docs / source map as each role and tenant |
| Extra fields in updates | resend a QA account's own update with `"role"`, `"status"`, `"owner_id"`, read it back |
| Error handling | malformed input via `send` (broken JSON, wrong type, a `'`) |
| Sign-in limiter | `send --security --repeat 10` (max 20) wrong passwords on a QA account |
| Sign-out | sign out, then replay a recorded request |
| Redirect parameter | `?next=https://example.com` after sign-in |
| Upload | an `.svg` / `.html` file as a QA user: served from the app's own origin as that type? |

## Evidence

Text, not screenshots: the curl in `repro_curl`, headers/response in `evidence` (`add`
masks secret-looking values to 4 characters). Never screenshot or paste a secret, token or
another person's data; say where it is and that it must be rotated.

## Never

- Brute force, credential stuffing, fuzzing at volume, denial of service.
- Testing production, third-party services (payment, LINE, maps) or other people's data.
- Bypassing authentication or payment for real.
- Keeping, printing or committing any secret you find.

Category `Security`; oracle names the standard (e.g. "OWASP ASVS V3 session cookies
HttpOnly"); severity Critical for exposed live secrets or broken access control.
