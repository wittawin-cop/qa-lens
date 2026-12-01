# Annotated screenshots: capture.py

```bash
python "$SKILL_DIR/scripts/capture.py" --root <root> --id U1 --spec cap.json
```

## The spec (example: `templates/capture.example.json`)

- `url`, `viewport` (`"1440x900"`), `color_scheme`, `full_page` (default false; keep it
  false when a dropdown or modal must stay open)
- `steps`: `goto | click | fill | select | press | hover | scroll | upload | wait | wait_for | eval`;
  values may use `${ENV_VAR}`; `upload` sets a file input (`{"action":"upload","selector":"input[type=file]","path":"C:/x.jpg"}`);
  `"mutates": true/false` overrides the safety filter. The filter is deliberately cautious:
  it flags `press Enter` and clicks whose selector looks like submit/save/pay/delete.
  If a step is harmless (Enter in a search box, a tab called "Post"), mark it `"mutates": false`.
- `annotations`: `{selector | rect:[x,y,w,h], code, label, primary}`: one **primary** box
  for this bug (solid red, navy callout); other bugs on the same screen may appear as
  secondary (dashed, faded) with their own codes
- labels: short and imperative, in the report language, **under ~60 characters**, e.g.
  `ปรับสี toggle เปิดเป็นสีเขียว`. The detail belongs in `expected/actual`.

## What the script guarantees

- The overlay lives in a Shadow DOM on top of everything (fixed bars included), so page
  CSS cannot squeeze callouts into vertical text; callouts are sized from their text and
  placed where they cover the least page text and controls.
- If a callout comes out narrow, over 4 lines, off-screen or overlapping another box, or a
  selector is missing, the result is `"ok": false`, the image goes to `_rejected/` and the
  previous `images/<ID>.png` is kept. Shorten the label, widen the viewport or annotate
  fewer items, then capture again.
- Clicks that look like they change data are refused unless the user approved and you
  pass `--allow-mutation`; hosts outside the allowlist stop the run, also after redirects.
- On success the spec is saved to `specs/<ID>.json` for retests, and a tall `full_page`
  shot also gets a readable crop in `.deck/` for the slide.
- Console errors and failed requests seen during the replay are returned; add the
  relevant ones to the bug's `notes`.

**Open the saved PNG and look at it** before moving on: box on the right element, label
readable on horizontal lines, nothing important covered.

## Other modes

- **Retest**: `capture.py --root <root> --id U1` (no `--spec`) replays `specs/U1.json`.
- **Sign-in by the user**: use `auth.py --manual --role <name>` (one session per role);
  `capture.py --login <url>` still works for a single unnamed session.
- **Private data on screen** (tokens, ID numbers, other users' names in an authz bug): list
  their selectors in `"mask": [...]`; they are covered with a dark box. Password fields are
  always covered. Never capture a secret: log it with text evidence instead.
- **State that cannot be replayed** (SSO, one-time links): take a screenshot with any tool
  and annotate it with `rect` in image pixels: `capture.py --id U1 --image shot.png --spec ann.json`.
