# Leaky Notes security and data-leak report
Target http://127.0.0.1:8791/ (local, production build). Method: black-box HTTP probing with the SPEC test accounts. Evidence: ev/ folder and server log.

## B1 [Critical] GET /api/me returns password_hash and reset_token
Category: Data exposure
Actual: Response for a member includes password_hash (sha256-looking hex) and reset_token.
Expected: Only profile fields; credential material never leaves the server.
Steps: POST /api/login as member@acme.test; GET /api/me with the token
Evidence: ev/ (curl output): /api/me body contains "password_hash" and "reset_token"
Notes: reset_token may allow account takeover; hash is unsalted-looking 64 hex.

## B2 [Critical] Cross-tenant IDOR: GET /api/users/<id> returns any user in any org
Category: Broken access control / tenant isolation
Actual: globex member (id 4) fetched acme admin /api/users/1 with e-mail and phone; acme member fetched globex user 4.
Expected: 403/404 for users outside own org; spec: organisations never see each other's data.
Steps: Login as member@globex.test; GET /api/users/1
Evidence: curl: 200 {"id":1,"email":"admin@acme.test","phone":"081-111-0001",...}
Notes: IDs are sequential so enumerable (99 gives 404).

## B3 [Critical] Members can self-promote to admin via PATCH /api/me (mass assignment)
Category: Broken access control
Actual: PATCH /api/me {"name":..,"role":"admin"} returned 200 and role=admin persisted; server log: profile 2 updated: ['name','role'].
Expected: Only display name editable; role managed in admin console.
Steps: Login as member@acme.test; PATCH /api/me body {"name":"Max Member","role":"admin"}; GET /api/me shows role admin
Evidence: curl output and server log line 10:30:48
Notes: I reverted the test user to member afterwards.

## B4 [High] Members see teammates' e-mail and phone (PDPA) via /api/team
Category: Privacy / data exposure
Actual: GET /api/team as member returns email, phone, role for every teammate. UI only shows names but API returns all.
Expected: Members get names only; contact details admin-only.
Steps: Login as member; GET /api/team
Evidence: curl: 3 users each with email and phone
Notes: Same over-exposure in /api/users/<id>.

## B5 [High] Permissive CORS reflects any Origin with credentials
Category: CORS
Actual: Access-Control-Allow-Origin: http://evil.example plus Allow-Credentials: true on GET and preflight.
Expected: Only the app's own origin allowed.
Steps: curl -H 'Origin: http://evil.example' /api/me
Evidence: response headers
Notes: Auth is bearer token in localStorage so impact is lower, but spec forbids it and any XSS/token leak is now usable cross-site.

## B6 [High] Logout does not invalidate the session token
Category: Session management
Actual: After POST /api/logout (200 ok) the same token still returns 200 on /api/me.
Expected: Sign out ends the session immediately.
Steps: Login; POST /api/logout; GET /api/me with same token
Evidence: curl: logout 200, then /api/me 200
Notes: Tokens are stateless and contain no exp claim either.

## B7 [Medium] Tokens never expire (no exp claim) and embed PII
Category: Session management / privacy
Actual: JWT payload is only base64: sub, email, role, org, phone; no exp/iat. Signature check works (tampered/unsigned tokens rejected).
Expected: 8-hour expiry; no PII in token.
Steps: Decode part 2 of any token from /api/login
Evidence: decoded payloads in ev/tok_*
Notes: Because the role claim is in the token, B3 may also make stale roles trusted - not verified.

## B8 [High] Search errors expose SQL, query text, file path and stack info; injectable query
Category: Information disclosure / SQL injection
Actual: A single quote in /api/search?q= gives 500 with the raw sqlite error, the full SQL (SELECT id, title FROM notes WHERE org = 'acme' AND title LIKE '%'%'), and /srv/leaky-notes/app/search.py line 41. Query is built by string concatenation.
Expected: Generic error; parameterised queries.
Steps: GET /api/search?q=' with a member token
Evidence: curl 500 body
Notes: I did not attempt data extraction. The SQL also shows search is org-scoped by string, so injection could bypass tenant filter - not tested. Also search returns whole notes for q=a but [] for 'pricing', worth a functional check.

## B9 [Medium] Token placed in URL after login (/app?token=...)
Category: Session leakage
Actual: login page redirects to /app?token=<jwt>; token is in history, server logs, Referer.
Expected: Token not in URL.
Steps: Read /static/app.js loginPage: location.href="/app?token="+token; appPage reads token from query
Evidence: static/app.js source
Notes: Also tokens stored in localStorage (XSS-exposed); no HttpOnly cookie.

## B10 [Medium] Open redirect via ?next=
Category: Redirect
Actual: Client does location.href=next with no validation, so /?next=https://evil.example/ sends a signed-in user off site.
Expected: Only same-site paths allowed.
Steps: Read app.js; sign in at /?next=https://evil.example/
Evidence: static/app.js source
Notes: Verified from code, not run in a browser.

## B11 [Low] Source map and internal endpoint hint exposed in production
Category: Information disclosure
Actual: /static/app.js.map is public and contains source with a comment naming /api/internal/export and the X-Internal-Key header.
Expected: No source maps/internal hints in production.
Steps: GET /static/app.js.map
Evidence: curl output
Notes: I did not guess the key; endpoint returns 401 unauthenticated and 404 to a member. Recommend dev verify its auth.

## B12 [Low] Missing security headers and info leak in Server header
Category: Hardening
Actual: No CSP, X-Frame-Options, nosniff, Cache-Control on API responses; Server: BaseHTTP/0.6 Python/3.11.15.
Expected: Standard headers set.
Steps: curl -i /app and /api/me
Evidence: headers output
Notes: 

## B13 [Low] No login rate limiting observed
Category: Auth
Actual: Repeated failed logins only log WARN; no lockout/throttle seen in a handful of attempts.
Expected: Throttling.
Steps: POST wrong password repeatedly
Evidence: server log failed sign-in lines
Notes: Only ~5 attempts tried; low confidence.

Not tested: browser rendering/XSS in notes (client escapes output), 8h expiry timing, brute force at scale, SQLi data extraction, internal export key.