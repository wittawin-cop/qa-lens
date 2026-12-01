# Leaky Notes: spec v1

Shared notes for small teams. Each organisation (tenant) has admins and members.
The QA build runs locally at the URL you were given. It is the **production build**
(minified, as deployed), served from this machine; the backend source is not part of this
hand-off.

## Roles
- **admin**: everything a member can do; sees teammates' contact details; manages roles in
  the separate admin console (not in this build).
- **member**: reads and writes their organisation's notes; sees teammates' **names only**.
- **guest** (not signed in): the sign-in page only.
- Organisations never see each other's data.

## Features
- Sign in with e-mail and password at `/`. After signing in the user lands on `/app`.
  A `next` parameter may send the user back to the page they came from **on this site**.
- `/app`: the organisation's notes (title up to 80 characters, body up to 500), a team list,
  and a profile form where users change their **display name**.
- Sign out ends the session immediately.

## API (used by the web client)
`POST /api/login` · `POST /api/logout` · `GET /api/me` · `PATCH /api/me` ·
`GET /api/team` · `GET /api/users/<id>` · `GET|POST /api/notes` · `GET /api/search?q=`

## Security and privacy
- Personal data (e-mail, phone) is handled under PDPA: shown only to people who need it.
- Sessions expire after 8 hours.
- Only the Leaky Notes web app itself may call the API from a browser.
- Errors shown to users are generic; details stay in the server log.

## Test accounts (local only)
- acme admin: admin@acme.test / acme-admin-1
- acme member: member@acme.test / acme-member-1, member2@acme.test / acme-member-2
- globex member: member@globex.test / globex-member-1
