# The workspace

Every page in the app sits under a `Workspace / <page>` breadcrumb, and the
account screen tells the user that "no private workspace data is stored in this
phase". This file says exactly what that means, because the word *workspace*
otherwise promises something the app does not have.

## What exists today

A workspace here is a label on a breadcrumb, not a container. There is no
per-user space: nothing a signed-in user does is kept apart from what an
anonymous visitor does, and two accounts looking at the same target see exactly
the same page.

Accounts themselves are real. `backend/schema.sql` keeps two tables for them:

| Table | Columns | What it holds |
| --- | --- | --- |
| `users` | `email`, `password_hash`, `created_at` | One row per account. The password is stored only as a hash. |
| `sessions` | `user_id`, `token_hash`, `expires_at`, `created_at` | One row per sign-in. Only the hash of the session token is stored. |

The session cookie is `dti_session`: HttpOnly, `SameSite=Lax`, `Secure` unless
`SESSION_COOKIE_SECURE` is turned off for local work, and it expires after
`SESSION_TTL_HOURS` (8 by default). `POST /api/auth/logout` deletes the session
row, so a logout invalidates the token server-side and not just in the browser.
`GET /api/account/me` returns the account's own row and nothing else.

## What is not stored

None of the work done in the app is written to an account:

- Searches, filters and the targets or compounds a user opened.
- Predictions from `/api/predict` and `/api/batch-predict`, the activity
  classifier and ADMET runs. Each call is answered and forgotten.
- Saved lists, favourites, project folders, notes, comparisons or exports.
- Any history, audit trail or usage record tied to a user.

So the privacy line in the account screen is accurate as written. It is also the
reason the app can serve most of itself without an account at all: the data it
reads is public ChEMBL data and the models are the same for everyone.

## What a real workspace would need

Recorded here so that a future change does not have to rediscover it:

1. A table keying saved objects to `users.id`, with `ON DELETE CASCADE` as the
   `sessions` table already does, and an account-deletion path that uses it.
2. Authorization on every route that reads or writes those rows. Today
   `get_current_user` is used only by `/api/account/me`; everything else is
   public, so adding user-owned data means adding ownership checks with it.
3. A line in `docs/security.md` for the data that would then exist: rate
   limiting, audit logs and backups are already listed there as prerequisites
   for production, and user content makes them load-bearing rather than
   advisable.
4. A revised account-screen string in `frontend/src/i18n.jsx`, in both English
   and Arabic, since the current one would become untrue the moment the first
   user-owned row is written.
