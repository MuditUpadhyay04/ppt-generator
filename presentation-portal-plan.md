# Presentation Portal — Implementation Plan for Claude Code

## 1. What this is

A small web portal where a non-technical user ("Uncle") uploads a document and later receives a finished Google Slides presentation. A human operator ("Me") processes each job manually using Claude in Chrome + the Gemini panel in Google Slides. The portal is the mailbox and status board between the two.

**Critical constraint — read first:** This app contains **zero browser automation and zero AI generation logic**. The deck generation happens entirely outside this codebase (operator drives it manually). The app's only jobs are: accept uploads, store job state, display status/progress, relay Q&A messages, and serve the finished deck link. Do not add Playwright, Puppeteer, headless Chrome, or any Anthropic/Gemini API calls to this project.

## 2. Architecture

```
Uncle's browser ──> Portal (SPA) ──> Cloudflare Worker (API) ──> Google Drive (storage)
                                                                    │
Operator ──> Operator view (same SPA, auth'd) ──> same Worker ──────┘
Operator (outside the app) ──> Claude in Chrome ──> Google Slides + Gemini panel
```

- **Frontend:** Single-page app. Vanilla JS + minimal CSS or Preact — no heavy framework. Served via Cloudflare Pages.
- **API:** One Cloudflare Worker.
- **Storage:** Operator's Google Drive via Drive API (server-side OAuth refresh token stored as Worker secret). Each job = one Drive folder containing the uploaded doc + `job.json` + (eventually) the deck link.
- **No database.** `job.json` per job is the source of truth. A single `index.json` at the root lists job IDs for fast listing.

### Drive folder layout

```
/PresentationPortal/
  index.json                      # ["job_2026_001", "job_2026_002", ...]
  /job_2026_001/
    job.json                      # full job state (schema below)
    source.docx                   # uploaded document (original filename preserved in job.json)
```

## 3. Data model — `job.json`

```json
{
  "id": "job_2026_001",
  "createdAt": "2026-07-14T18:30:00Z",
  "title": "Q3 Sponsor Update",
  "sourceFile": { "name": "sponsor-update.docx", "driveFileId": "..." },
  "context": {
    "audience": "Potential corporate sponsors",
    "slideCount": "8-10",
    "tone": "formal",
    "styleMatch": "Comet Robotics red/white brand",
    "notes": "Emphasize the TI partnership"
  },
  "status": "building",
  "stages": [
    { "key": "uploaded",  "label": "Uploaded",             "at": "2026-07-14T18:30:00Z" },
    { "key": "reading",   "label": "Reading the document",  "at": "2026-07-14T19:02:00Z" },
    { "key": "designing", "label": "Designing the layout",  "at": null },
    { "key": "building",  "label": "Building slides",       "at": null },
    { "key": "reviewing", "label": "Reviewing",             "at": null },
    { "key": "ready",     "label": "Ready",                 "at": null }
  ],
  "messages": [
    { "from": "operator", "text": "Should the budget slide show exact figures?", "at": "..." },
    { "from": "uploader", "text": "Round numbers are fine.", "at": "..." }
  ],
  "needsInfo": false,
  "result": { "slidesUrl": null, "note": null }
}
```

### Status values
`uploaded` → `reading` → `designing` → `building` → `reviewing` → `ready`, plus a parallel flag `needsInfo` (question pending) and terminal `failed` (with `result.note` explaining).

**Progress rule (non-negotiable):** Stages advance ONLY when the operator explicitly updates them via the operator view. No timers, no fake animation, no percentages. Discrete named stages only. A stage with `at: null` renders as pending; the last non-null stage is "current."

## 4. API endpoints (Worker)

All responses JSON. Uploader routes require the uploader link token; operator routes require the operator token (see Auth).

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/api/jobs` | uploader | Create job: multipart form (file + context fields). Creates Drive folder, uploads file, writes job.json, appends to index.json. Returns job id. |
| GET | `/api/jobs` | uploader or operator | List jobs (id, title, status, needsInfo, createdAt). Uploader sees all jobs (single-family tool — no multi-tenant logic needed). |
| GET | `/api/jobs/:id` | uploader or operator | Full job.json. |
| POST | `/api/jobs/:id/messages` | uploader or operator | Append message `{from, text}`. If from=operator, set `needsInfo: true`; if from=uploader, set `needsInfo: false`. |
| POST | `/api/jobs/:id/stage` | operator only | Advance stage: `{key}`. Sets `at` timestamp, updates `status`. |
| POST | `/api/jobs/:id/result` | operator only | Set `{slidesUrl}` and mark ready (auto-advances remaining stages). |
| POST | `/api/jobs/:id/fail` | operator only | Mark failed with `{note}`. |

Polling model: frontend polls `GET /api/jobs` every 15s on the list view and `GET /api/jobs/:id` every 10s on the detail view. No websockets — not worth it at this scale.

## 5. Auth (keep it proportional)

This is a family tool, not a product. Two secret tokens, both Worker secrets:

- **Uploader token:** embedded in the URL Uncle bookmarks: `https://portal.example.com/#/u/<UPLOADER_TOKEN>`. The SPA reads it from the hash and sends it as a header.
- **Operator token:** same mechanism, different token, unlocks operator controls.

No accounts, no passwords, no OAuth for Uncle. Document clearly in the README that anyone with the link has access, and tokens can be rotated by changing the Worker secret.

The **Google OAuth refresh token** (operator's Drive) lives only as a Worker secret (`GOOGLE_REFRESH_TOKEN`, plus `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`). The Worker exchanges it for access tokens on demand and caches in memory. Never expose it to the frontend.

## 6. Frontend — two views, one SPA

### Uploader view (Uncle)
1. **Job list:** cards with title, created date, status pill, and a red "1 question waiting" badge when `needsInfo`. Ready jobs show a big "Open Presentation" button (the Slides URL).
2. **New presentation form:** file input (.docx, .pdf, .txt, .md; max 15 MB) + the front-loaded context questions:
   - Who is this presentation for? (short text)
   - Roughly how many slides? (select: <5 / 5-10 / 10-20 / operator decides)
   - Tone? (select: formal / friendly / fun)
   - Anything else I should know? (textarea, optional)
3. **Job detail:** progress pipeline (the six stages, current one highlighted, completed ones checked), message thread with reply box, result link when ready.

### Operator view (Me)
Same job list + detail, plus per-job controls: advance-stage buttons (one click per stage), "Ask a question" box, "Attach result URL" field, "Mark failed" with note. Also a "Download source document" link (Drive file).

### Design notes
- Mobile-friendly first — Uncle will likely use a phone.
- Large touch targets, plain language, no jargon. Status labels are the human-readable ones from job.json.
- Progress pipeline: horizontal stepper on desktop, vertical on mobile. No percent numbers anywhere.
- Empty states matter: "No presentations yet — upload a document to get started."

## 7. Notifications (Phase 4, optional but recommended)

When `needsInfo` flips true, and when status hits `ready`, send Uncle an email: subject "Your presentation has a question" / "Your presentation is ready", body contains the deep link. Implement via Resend (free tier) with `RESEND_API_KEY` as a Worker secret and `UNCLE_EMAIL` as a config var. Mirror notifications to the operator on new job creation and new uploader replies (`OPERATOR_EMAIL`). Wrap all email sends in try/catch — a failed email must never fail the request.

## 8. Project structure

```
/portal
  /src
    /worker
      index.ts          # router
      drive.ts          # Drive API client (token refresh, folder/file CRUD, job.json read/write)
      jobs.ts           # job handlers
      auth.ts           # token checks
      email.ts          # Resend wrapper (Phase 4)
    /web
      index.html
      app.js            # SPA: hash router, views, polling
      styles.css
  wrangler.toml
  README.md             # setup: Google Cloud project, OAuth consent, getting refresh token, secrets, deploy
```

## 9. Implementation phases (each independently testable)

**Phase 1 — Local skeleton with mock storage.**
Worker with all endpoints backed by an in-memory store (behind a `StorageAdapter` interface). Full SPA with both views working against it. Acceptance: create job via form → appears in list → operator advances stages → uploader sees progress update on poll → Q&A round-trip works → result URL renders.

**Phase 2 — Drive storage adapter.**
Implement `drive.ts` behind the same interface: token refresh flow, create folder, upload file (multipart), read/write job.json, maintain index.json. Handle Drive's eventual-consistency by treating job.json read-after-write with one retry. Acceptance: same Phase 1 flows, but files and job.json visibly appear in the operator's real Drive.

**Phase 3 — Hardening.**
File validation (type, size), input sanitization on all text fields (render as text, never HTML), concurrency guard on job.json writes (last-write-wins is acceptable at this scale, but read-modify-write within one request), graceful error states in the UI, token rotation documented.

**Phase 4 — Email notifications.** As §7.

**Phase 5 — Deploy.**
Cloudflare Pages (web) + Worker, `wrangler.toml` config, secrets via `wrangler secret put`, README walkthrough for: creating the Google Cloud project, enabling Drive API, OAuth consent (internal/testing mode is fine), obtaining the refresh token via a one-time local script (include that script in `/scripts/get-refresh-token.js`), and setting all secrets.

## 10. Explicit non-goals (do not build)

- No browser automation of any kind inside this app.
- No Claude/Gemini API calls — generation is manual and external by design.
- No user accounts, no multi-tenancy, no admin dashboard beyond the operator view.
- No automatic/timed progress. Progress advances only by operator action.
- No websockets/SSE — polling is sufficient.
- No slide transitions handling, thumbnails, or deck preview — the result is a plain Google Slides URL.

## 11. Environment variables / secrets

| Name | Type | Purpose |
|---|---|---|
| `UPLOADER_TOKEN` | secret | Uncle's link token |
| `OPERATOR_TOKEN` | secret | Operator's link token |
| `GOOGLE_CLIENT_ID` | secret | OAuth client |
| `GOOGLE_CLIENT_SECRET` | secret | OAuth client |
| `GOOGLE_REFRESH_TOKEN` | secret | Operator Drive access |
| `DRIVE_ROOT_FOLDER_ID` | var | The /PresentationPortal folder |
| `RESEND_API_KEY` | secret | Phase 4 |
| `UNCLE_EMAIL`, `OPERATOR_EMAIL` | var | Phase 4 |

## 12. Definition of done

Uncle can: open his link on a phone, upload a doc with the four context answers, watch real stage-by-stage progress, answer a question when badged, and open the finished Slides link — without ever seeing Google Drive, a login screen, or an error he can't understand. Operator can run an entire job (claim → stages → question → result) from the operator view in under ten clicks.
