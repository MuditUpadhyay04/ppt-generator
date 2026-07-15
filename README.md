# Presentation Portal

A small web portal that sits between a non‑technical uploader ("Uncle") and a
human operator ("you"). Uncle uploads a document and later opens the finished
Google Slides link; you do the actual deck‑making by hand and drive the job's
status from an operator view. **This app contains no AI and no browser
automation** — it's the mailbox and status board, nothing more.

- **Worker** (Cloudflare) — the API.
- **D1** (SQLite) — job state **and** the full operator ↔ uploader conversation.
- **R2** — the uploaded document (locally and by default). Swappable for Google
  Drive by setting Google credentials.
- **Static SPA** — two views (uploader / operator), served by the same Worker.
- Progress advances **only** when the operator clicks. No timers, no fake %.

## Run it locally

```bash
npm install
npm run db:local     # apply the schema to a local database
npm run dev          # http://localhost:8787
```

Open in a browser (tokens come from `.dev.vars`):

- **Uncle (uploader):** http://localhost:8787/#/u/uncle-dev
- **You (operator):** http://localhost:8787/#/o/operator-dev

Upload a document as Uncle, then open the operator link to advance stages, ask a
question, and attach the finished Slides link — you'll see Uncle's view update on
its next poll.

## Deploy to Cloudflare

```bash
npx wrangler login
npx wrangler d1 create portal            # paste the printed database_id into wrangler.toml
npm run db:remote                        # apply schema to the real D1
npx wrangler r2 bucket create portal-files
npx wrangler secret put UPLOADER_TOKEN   # a long random string for Uncle's link
npx wrangler secret put OPERATOR_TOKEN   # a different one for you
npm run deploy
```

Your links are then:
`https://<name>.<subdomain>.workers.dev/#/u/<UPLOADER_TOKEN>` (Uncle) and
`…/#/o/<OPERATOR_TOKEN>` (you). Anyone with a link has access — rotate a token by
changing the secret and redeploying, then hand out the new link.

## Optional — store uploads in your Google Drive

Without this, uploaded files live in R2 and everything works. To put them in your
Drive instead:

1. Google Cloud Console → new project → **enable the Drive API**.
2. Configure the OAuth consent screen (Internal or Testing is fine).
3. Create an **OAuth client → "Web application"** with redirect URI
   `http://localhost:5590/callback`.
4. `GOOGLE_CLIENT_ID=... GOOGLE_CLIENT_SECRET=... npm run token` → copy the refresh token.
5. Store the three secrets:
   `npx wrangler secret put GOOGLE_CLIENT_ID` (and `GOOGLE_CLIENT_SECRET`, `GOOGLE_REFRESH_TOKEN`).
6. Optional: set `DRIVE_ROOT_FOLDER_ID` in `wrangler.toml` to a folder id.

When those are present the Worker uploads documents to Drive; "Download source
document" in the operator view still works either way.

## Optional — email notifications (Resend)

Set the `RESEND_API_KEY` secret and the `UNCLE_EMAIL` / `OPERATOR_EMAIL` vars.
Emails fire on: new job (→ you), question (→ Uncle), reply (→ you), ready (→ Uncle).
A failed send never fails the request. (Resend needs a verified sender to reach
arbitrary inboxes — change the `from` address in `src/worker/email.ts`.)

## Secrets & config

| Name | Kind | Purpose |
|---|---|---|
| `UPLOADER_TOKEN` | secret | Uncle's link token |
| `OPERATOR_TOKEN` | secret | Your link token |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` / `GOOGLE_REFRESH_TOKEN` | secret | Drive uploads (optional) |
| `DRIVE_ROOT_FOLDER_ID` | var | Drive folder for uploads (optional) |
| `RESEND_API_KEY` | secret | Email (optional) |
| `UNCLE_EMAIL` / `OPERATOR_EMAIL` | var | Email recipients (optional) |

## Layout

```
schema.sql              D1 schema (jobs, stages, messages)
wrangler.toml           Worker + D1 + R2 + assets config
scripts/get-refresh-token.mjs   one-time Google refresh-token helper
src/worker/             index.ts (router) · db.ts · auth.ts · files.ts (R2+Drive) · email.ts · jobs.ts · util.ts
src/web/                index.html · app.js · styles.css   (the SPA)
```

## By design, not built

No browser automation, no Claude/Gemini calls, no user accounts, no fake/timed
progress, no websockets. Deck generation is manual and external — the app just
tracks it.
