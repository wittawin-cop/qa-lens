# Mini Booking: spec v1

Room booking for companies. Run: `python server.py --port 8770`.

## Roles
- **company_admin**: sees and approves all bookings of **their own company**, manages its users (`/admin`).
- **user**: books rooms and sees/cancels **only their own** bookings (`/bookings`).
- **guest** (not signed in): only the login and forgot-password pages.
- Companies never see each other's data.

## Bookings
- A booking needs a room and 1 to the room's capacity seats (Meeting 1: 4, Board: 10).
- New bookings are `requested`; only a company admin approves them, and nobody approves their own booking.
- Status flow: requested → approved → checked_in. Cancelled from requested or approved only;
  a checked-in booking cannot be cancelled. Check-in only from approved.
- The note is plain text, max 60 characters, shown as text.

## Accounts
- Forgot password always answers the same message, whether or not the email has an account.
- After 5 wrong passwords an account is locked for 15 minutes.

## Test accounts (local only)
- company_admin: admin@acme.test / admin-pass-1
- user: user1@acme.test / user-pass-1, user2@acme.test / user-pass-2
- user in another company: user@globex.test / globex-pass-1
