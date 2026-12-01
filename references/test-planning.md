# Test planning and coverage

Read this before the browser pass. A senior tester decides **what matters and what will
not be covered** before testing, and says so in the report. A report that lists five
bugs but not what was checked cannot be trusted by the person who has to ship.

## 1. Gather the sources (the "claims")

Look for, in this order, and list what you used in the plan's `sources`:
- spec / PRD / acceptance criteria / user stories (`spec.md`, `docs/`, tickets the user names)
- README and in-app copy (what the product promises the user)
- routes and pages (router config, `pages/`, MPA entries such as `vite.config.js` inputs)
- the branch diff, if the user asks to test a change (`git diff main...HEAD --name-only`)

No written spec? Say so in the plan and use the product's own behaviour and comparable
products as the yardstick (see `oracles-and-confidence.md`).

## 2. Build the coverage areas with SFDIPOT

Walk the seven product elements and write one area per thing worth testing. Aim for
8–20 areas for a small app; more for a big one. Every element should appear at least
once, even if only as "Not tested" with a reason.

| Element | Ask | Typical areas |
|---|---|---|
| **S**tructure | What is it made of? | pages and routes exist, assets load, build vs dev differences |
| **F**unction | What does it do? | each feature in the spec, search/filter/sort, forms, calculations |
| **D**ata | What does it process? | empty, max length, Thai + emoji, special characters, duplicates, invalid IDs in URLs |
| **I**nterfaces | How does it connect? | API errors, third parties (payment, login, maps), share links / OG cards, file upload |
| **P**latform | What does it run on? | mobile 390px, desktop 1440px, light/dark, language toggle, slow network |
| **O**perations | How is it used? | the main user journey end to end, back button, refresh mid-flow, two tabs |
| **T**ime | What about timing? | double submit, loading states, session expiry, dates/time zones, cache after deploy |

Give each area a **risk** (High / Medium / Low) = how likely it breaks × how bad it is.
Money, data loss, login, permissions and the main journey are High. Test High areas first
and deepest: **state-changing flows and permissions before looks**; a11y/UI candidates from
the probe come after.

Mark areas with a `kind` so `check` can see the plan is complete:
- `"kind": "flow"`: a journey that changes data (book → approve → check-in → cancel).
  Required when the run may change data.
- `"kind": "authz"`: who may do what (role matrix, IDOR, self-approval). Required when two
  or more roles are configured. One area per important resource is typical.
- `"kind": "security"`: data exposure (data in API responses, tokens in
  the browser, secrets). Always required; active checks belong to security mode.

```bash
python "$SKILL_DIR/scripts/qa_lens.py" plan --root <root> --json plan.json
```

```json
{
  "sources": ["spec.md v0.1", "vite.config.js inputs"],
  "areas": [
    {"area": "Booking lifecycle: book, approve, check-in, cancel", "element": "Time", "risk": "High", "kind": "flow"},
    {"area": "Bookings: who may read/approve whose", "element": "Interfaces", "risk": "High", "kind": "authz"},
    {"area": "Search by name / template number", "element": "Function", "risk": "Medium", "source": "spec 3.1",
     "checks": ["number only", "#number", "Thai name", "no match", "English mode"]},
    {"area": "Payment page states", "element": "Interfaces", "risk": "High", "source": "spec 3.3"}
  ]
}
```

The script answers with `missing_elements`: add an area for each, or accept the gap
consciously (it will show as not planned).

## 3. Design the tests inside each area

Use the technique that fits; write the cases into `checks`:
- **Equivalence classes**: one value per class (valid / empty / too long / wrong type).
- **Boundary values**: min−1, min, max, max+1 (e.g. a 40-char limit: 39, 40, 41; counters show 40/40?).
- **State transitions**: draw the states (draft → confirm → paid → done) and try every
  arrow, including the ones that should not exist (back after pay, refresh on confirm).
- **Decision table**: for rules with several inputs (logged in × has draft × template exists).
- **Error guessing**: what usually breaks here (double click, slow API, stale cache, timezone).

## 4. Record the outcome of every area

```bash
python "$SKILL_DIR/scripts/qa_lens.py" cover --root <root> --id AR3 --status Tested --bugs F2 U1
python "$SKILL_DIR/scripts/qa_lens.py" cover --root <root> --id AR7 --status Blocked --note "needs LINE login"
```

Statuses: `Tested`, `Partly tested` (say what was left), `Not tested` (say why),
`Blocked` (say by what). A plan where everything is "Tested" with no notes is a red flag:
be honest about depth. `check` refuses to pass while any area is still `Planned`.
