# Side effects: what the screen does not show

Many real bugs are only visible after the click: the wrong email, a 500 in the server log
while the page says "saved", a row with the wrong owner, a job that never runs. Look for
these channels at the start of the run and say which ones you could use.

## Find the channels yourself

- `docker-compose.yml` / `compose.yaml`: services such as `mailhog`, `mailpit`, `db`,
  `postgres`, `mysql`, `redis`, `worker`, `scheduler`; their ports.
- `.env.example`, `.env` (read for names only; do not print secrets), `package.json`
  scripts, `Procfile`, `Makefile`: database URL names, log locations, worker commands.
- Where the dev server writes logs (the terminal you started, `logs/`, `.dev-logs/`).

Tell the user in one line what you found and will read, e.g. "reading `docker compose logs api`
and Postgres (read-only) at localhost:5432".

## Server logs

`docker compose logs --since 5m <service>`, `tail` the log file, or read the dev-server
output. After each action, look for errors, stack traces, warnings, and requests the UI
fired that failed silently. A 500 behind a "success" toast is a High bug.

## Database: read-only, always

Use a read-only session so a typo cannot change anything:
- Postgres: `psql "$URL" -c "BEGIN READ ONLY; SELECT ...; ROLLBACK;"` (or `SET default_transaction_read_only = on`)
- MySQL: `START TRANSACTION READ ONLY; SELECT ...; ROLLBACK;`
- SQLite: open with `file:path?mode=ro` (`sqlite3 'file:app.db?mode=ro'`)
- Mongo: `find` / `countDocuments` only.

Check after each state change: the row exists once (not twice), belongs to the right
user/company, has the right status and timestamps (time zone!), soft-deleted rows stay
hidden. Never run INSERT/UPDATE/DELETE/DDL; never dump personal data into the report
(quote ids and fields, mask names and emails).

## Email (when a catcher exists)

- Mailpit: `GET http://localhost:8025/api/v1/messages`, then `/api/v1/message/<ID>`
- MailHog: `GET http://localhost:8025/api/v2/messages`

Check: sent at all, sent once, to the right person (not to every admin, not to someone
outside the company), correct links (host, token, language), no internal data leaked.

## Scheduled jobs and time

If behaviour depends on time (auto check-in, expiry, reminders), find the job (cron
config, worker code) and either wait for it with a short polling loop or run its command
if the project exposes one. Then test what users can do after it ran (cancel after
auto check-in, use an expired invitation).

## Logging a side-effect bug

Oracle names the channel and the rule ("server log: 500 on POST /api/bookings while the
UI shows success"); evidence quotes the log line, the row (masked) or the email subject.
A screenshot of the UI plus the quoted evidence in `actual` is enough.
