# Roles, flows and business rules: does every role get exactly what it should?

Breadth tools (probe, axe) find what a page looks like. The expensive bugs live in **who
may do what, in which order, to whose data**. Spend most of a sandbox run here.
Everything below runs only where the run may change data (`init` says `may_change_data`),
on QA- data, and never against real outside services.

## 1. Map roles and power

From the config `roles`, routes, menus and server-side guards (middleware, policies,
`@Roles`, `if (user.role === ...)`), write down for each role what it should and should not
do. Give roles a `rank` in the config (higher = more power) so `apitest.py matrix` can tell
a privilege jump from shared data.

## 2. Record, then replay as others (authz matrix)

For every important page, as the role that owns it:

```bash
python "$SKILL_DIR/scripts/apitest.py" --root <root> record --role company_admin --url http://localhost:3000/apps/approvals
python "$SKILL_DIR/scripts/apitest.py" --root <root> record --role user --url http://localhost:3000/my/bookings --spec flow-book.json
python "$SKILL_DIR/scripts/apitest.py" --root <root> matrix      # every request × every other role + anonymous
python "$SKILL_DIR/scripts/apitest.py" --root <root> idor        # neighbouring numeric ids as the same role
```

Candidates come with a curl repro (`<COOKIE:role>` placeholder). Confirm before logging:
is the data really private to the owner? is the other role really lower? Then log it as
`Security` with `role`, `repro_curl` and an OWASP A01 oracle.

## 3. Check the state machine

Draw the states of each business object (booking: requested → approved → checked-in →
done / cancelled; invitation: sent → accepted / expired). Read the transition guards in the
code first (status checks, owner checks); then confirm each rule the code does not
clearly enforce with one request:

| Try | Example |
|---|---|
| a transition that should not exist | cancel after check-in, approve an already rejected request |
| doing it to yourself | approve your own request, invite yourself, rate your own booking |
| skipping a step | call the approve or confirm endpoint without the earlier step |
| doing it twice | double click, replay the same POST (`send --repeat 2`), two tabs |
| doing it late | expired invitation or token, after the end time, after the scheduler ran |
| doing it for someone else | change `userId` / `companyId` / `ownerId` in the body |
| boundaries | capacity = seats exactly, end before start, overlapping bookings, 0 / negative amounts |

Use the UI first; use `apitest.py send` to try what the UI does not offer.

## 4. Server-side rules for input

With `send` or the form, as a normal role, on QA- records:
- **Server-side validation**: values the form blocks (too long, wrong type, negative, HTML).
  Client-only validation is a bug.
- **Injection markers**: put `<i>QA-x</i>`, `"><b>QA</b>` and `{{7*7}}` into text fields and URL
  parameters, then view every page that shows them (as every role). Rendered HTML or `49`
  is a bug. Never use script payloads.
- **Text in URLs that pages echo** (error messages, search terms, invitation pages).

## 5. Accounts and sessions (code first)

With source, read the code before sending anything: it answers most of these exactly.
- **Same answer for unknown accounts**: compare login / forgot-password / sign-up responses
  for a known test email vs `qa-nobody-<random>@example.test` (one request each).
- **Sign-in limiter**: look for the limiter / lockout in code or config. No source: 3 wrong
  passwords on a QA account (`send --repeat 3`) only shows whether a message or 429
  appears; a full lockout check belongs to security mode.
- **Sign-out ends the session**: does the logout handler revoke the session/token
  server-side? Confirm once: sign out, then repeat one recorded GET as that role.
- **Profile/update endpoints accept only their own fields**: read the handler (allow-list
  vs `Object.assign(user, body)` / `**data`). Confirm once by adding one extra field
  (e.g. `"role"`) to a QA account's own update and reading it back.

## 6. Follow the side effects

After each state change, check what the user cannot see: emails, logs, database rows,
scheduled jobs. See `side-effects.md`.

## 7. Record what you created

Every record you create: `qa_lens.py data --what "booking QA-0412 room 3F-A (id 981)" --role user`.
It appears in the report's "Test data created" table.
