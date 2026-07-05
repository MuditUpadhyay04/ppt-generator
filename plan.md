# Document → Presentation Pipeline — Project Plan

**Status:** Design locked, ready to build.
**Purpose of this doc:** Shared reference so both contributors know the architecture, who owns what, and the exact data contracts between our parts. Read the **Contracts** section carefully — that's where our two halves meet.

---

## 1. What we're building

A pipeline that takes an uploaded document and produces a well-designed slide deck (starting as a **PDF**), saved to a retrievable location (Google Drive).

**The core design principle:** the deck's *content* is controlled by our own agents (so nothing gets dropped), and the deck's *visual design* comes from Lovable (which we trust for looks). These two jobs are kept separate on purpose.

**One-line flow:**

```
Upload → 3 research agents → 1 merged JSON → merge agent (slide plan)
       → Lovable (web deck) → Playwright (PDF) → Google Drive
```

---

## 2. Ownership split

| Steps | Description | Owner |
|-------|-------------|-------|
| 1–3 | Upload handling + 3 research agents → **one consolidated JSON** | **Friend** |
| 4 | Merge agent: research JSON → slide plan | **Me** |
| 5 | Lovable builds web deck from slide plan | **Me** + Lovable |
| 5.5 | Playwright renders deck URL → PDF | **Me** (separate headless-browser deployment) |
| 6 | Apps Script saves PDF → Google Drive | **Me** |
| 7 | Northflank assembly / deployment | **Me** (last) |

---

## 3. Full pipeline detail

### Step 1–3 — Research (Friend's scope)
- User uploads a document.
- Three Claude agents research it **in parallel**.
- **Hard rule:** each agent uses the uploaded document as its **only source**. No outside knowledge, no invented facts. Each agent must be prompted to refuse to add anything not grounded in the document.
- The three agents' outputs are **consolidated into a single JSON object** (friend's side does the combining) and handed to Step 4.
- **Model recommendation:** Haiku 4.5 for these — extraction/summarization is its strength and it's the cheapest tier. (Friend's call.)

### Step 4 — Merge agent (My scope, starting point)
- **Input:** the one consolidated JSON from Step 3 (see Contract A).
- **Job:** transform consolidated research into a **slide plan** (see Contract B).
- **Critical constraint (anti-drop):** every `key_finding` in the input must appear in at least one slide. If content doesn't fit, **add slides — never silently drop content.** This is the safeguard against the "lost 25% of slide info" problem we saw with Lovable's built-in tool.
- **Output:** structured slide-plan JSON.
- **Robustness:** the LLM occasionally returns invalid JSON. Handle it: validate the output; if invalid, a second model (or a retry) checks/regenerates it; if it still fails, exit with a clear "please retry" message to the user.
- **Model:** Haiku while wiring the plumbing; **tune and validate the prompt on Sonnet** (the production model), because prompt behavior differs between tiers. Model is a config variable so switching is one line.
- **Slide count:** chosen by the **user at upload time**, passed in as a parameter.

### Step 5 — Lovable (My scope + Lovable)
- **Input:** the slide-plan JSON from Step 4.
- **Job:** generate a web app — one page/section per slide — beautifully styled. The plan says *what content* goes where; Lovable decides *how it looks*.
- **Output:** a published/preview **URL**.
- **OPEN / RISKIEST UNKNOWN:** how to obtain that deck URL **programmatically** (via Lovable's MCP server at `https://mcp.lovable.dev`, or a published-app link). Prototype this immediately after Step 4 — if it's painful, it reshapes Step 5.
- **Note:** Lovable's MCP server is a Research Preview — expect it to work but possibly change.

### Step 5.5 — Playwright → PDF (My scope)
- **Input:** the Lovable deck URL.
- **Job:** headless browser loads the URL and exports **PDF**.
- **Required settings:** landscape, 16:9, one slide per page, **no margins**, `printBackground: true`. (Playwright defaults to A4/Letter portrait — must override or slides get cropped onto paper sizes.)
- **Runs on:** a dedicated Northflank headless-browser deployment whose only job is rendering.
- **Fidelity note:** keeping the deck as web → PDF preserves ~full fidelity of Lovable's design (no format translation loss). This is why we chose PDF over `.pptx`.

### Step 6 — Apps Script → Drive (My scope)
- **Input:** the PDF (base64) + a shared-secret token.
- **Job:** Google Apps Script Web App (deployed from scripts.google.com) writes the PDF to a Drive folder and returns the shareable link.
- **Why Apps Script:** it runs as the account owner with native Drive access, avoiding OAuth/service-account setup.
- **Auth:** deploy as "anyone with the link can access" + a shared-secret token the backend includes in the POST, which the script verifies. Keeps it simple without leaving the endpoint fully open. **The deployment URL is a secret — do not leak it.**
- **Decide at build time:** re-run same doc → overwrite existing file, or create a new one?

### Step 7 — Northflank assembly (My scope, last)
- Holds all API keys (Anthropic, Lovable, Apps Script secret) — this is why we're using a backend, not static HTML (keys must never live in browser code).
- Orchestrates the pipeline.
- Structure the job as **async**: the pipeline takes ~1–3+ minutes, longer than an HTTP request should hang. Pattern: submit → job ID → poll for status. User sees progressive status messages ("processing report," "designing slides," "rendering PDF," "saving") as it advances.

---

## 4. Contracts (the important part)

These are the exact data shapes passed between steps. **Both sides must build to these.**

### Contract A — Step 3 → Step 4 (Friend produces, I consume)

One consolidated JSON object:

```json
{
  "source_document": {
    "title": "Q3 Market Analysis Report",
    "type": "pdf"
  },
  "summary": "A concise 2-3 sentence overview of the entire document.",
  "key_findings": [
    {
      "id": "f1",
      "heading": "Revenue grew 34% YoY",
      "detail": "Full explanation of the finding, in the agents' own words, faithful to the source. Do NOT pre-summarize aggressively — carry the real content here.",
      "importance": "high",
      "supporting_quotes": [
        "Direct quote or data point pulled from the source document."
      ]
    },
    {
      "id": "f2",
      "heading": "Customer churn dropped to 4%",
      "detail": "...",
      "importance": "medium",
      "supporting_quotes": ["..."]
    }
  ],
  "themes": [
    "High-level theme, e.g. 'Growth'",
    "'Risk factors'"
  ],
  "data_points": [
    { "label": "Q3 Revenue", "value": "$4.2M", "context": "up from $3.1M in Q2" }
  ]
}
```

**Field notes for the friend:**
- **`key_findings`** is the heart of it. Each finding needs a unique **`id`** (`f1`, `f2`, …) — I use these IDs to verify nothing gets dropped.
- **`detail` must be faithful, not pre-summarized.** If your agents shorten `detail` too aggressively, information is lost *before* it reaches me, and no slide-planning can recover it. Err toward MORE detail.
- **`supporting_quotes`** enforces the "only source" rule and gives slides real substance.
- **Required fields (minimum):** `summary`, `key_findings` (each with `id`, `heading`, `detail`).
- **Optional but valuable:** `importance`, `supporting_quotes`, `data_points`, `themes`. **Let's agree which of these you'll always provide** so my merge agent can rely on them.

### Contract B — Step 4 → Step 5 (I produce, Lovable consumes)

The slide plan:

```json
{
  "deck_meta": {
    "title": "Q3 Market Analysis",
    "subtitle": "Key findings and outlook",
    "slide_count": 7,
    "theme_hint": "professional / data-heavy"
  },
  "slides": [
    {
      "slide_number": 1,
      "layout_hint": "title",
      "title": "Q3 Market Analysis",
      "subtitle": "Key findings and outlook",
      "body": [],
      "data_point": null,
      "notes": "Opening slide. Set the context.",
      "source_findings": []
    },
    {
      "slide_number": 2,
      "layout_hint": "bullets",
      "title": "Revenue grew 34% year over year",
      "subtitle": null,
      "body": [
        "Q3 revenue reached $4.2M, up from $3.1M in Q2",
        "Growth driven primarily by enterprise segment",
        "Third consecutive quarter of double-digit growth"
      ],
      "data_point": null,
      "notes": "Emphasize consistency of growth, not just the number.",
      "source_findings": ["f1"]
    },
    {
      "slide_number": 3,
      "layout_hint": "big-stat",
      "title": "Customer churn",
      "subtitle": "Lowest on record",
      "body": [],
      "data_point": { "value": "4%", "label": "Q3 churn rate", "context": "down from 7% in Q2" },
      "notes": "Let the number carry the slide.",
      "source_findings": ["f2"]
    }
  ]
}
```

**Field notes:**
- **`layout_hint`** uses a **fixed vocabulary** so Lovable can reliably map each to a page design. **v1 set: `title`, `bullets`, `big-stat`.** (Can expand later to `two-column`, `quote`, `section-break` once the pipeline works end-to-end. Smaller set = easier for Lovable to nail first try.)
- **`body`** is an array of pre-split bullet strings (empty `[]` for layouts that don't use bullets).
- **`data_point`** is structured (value/label/context) for `big-stat` slides.
- **`source_findings`** lists which input finding IDs each slide covers. **This is the anti-drop safeguard:** after generation, verify every `key_finding.id` from Contract A appears in at least one slide's `source_findings`. If `f4` is in the input but no slide references it → dropped content caught programmatically.
- **`notes`** = speaker notes, faithful to source.

---

## 5. Build order

Working backward from "Northflank is last," and front-loading the riskiest unknown:

1. **Step 4 — merge agent** (my entry point; everything downstream depends on its output shape). Include JSON validation + retry from day one.
2. **Step 5.5 — Playwright URL → PDF**, tested against any Lovable deck URL. It's the riskiest unknown for *fidelity* — prove it looks good early.
3. **Step 5 — Lovable URL handoff**, once the PDF step works. This is the riskiest unknown for *plumbing* (getting the URL programmatically).
4. **Step 6 — Apps Script → Drive** (low risk, standard).
5. **Step 7 — Northflank assembly** (last).

---

## 6. Models & cost

Rates per million tokens (input/output), current as of mid-2026: Haiku 4.5 = $1/$5, Sonnet 4.6 = $3/$15, Opus 4.8 = $5/$25. Output costs 5× input.

**Recommended routing:**
- **Research agents (Step 3):** Haiku 4.5 — extraction is its strength, cheapest tier.
- **Merge agent (Step 4):** wire on Haiku, **tune/validate prompt on Sonnet**, run production on Sonnet (judgment about slide structure matters here).

**Rough cost per deck** (assuming ~20-page doc ≈ 15K tokens):
- All Haiku: ~$0.10/deck
- Research on Haiku + merge on Sonnet: **~$0.15/deck** (recommended)
- All Sonnet: ~$0.30/deck

**Cost levers to build in:**
- **Prompt caching:** all 3 research agents read the *same* document — cache it and agents 2 & 3 read at 90% off. Meaningfully cuts input cost.
- **Model routing:** cheap model for extraction, better model only for the reasoning step.
- **During development:** mock LLM calls / isolate the step being debugged rather than running full end-to-end every time.

**Testing budget:** realistically $10–40 total across development, not per day.
**Note:** cost scales linearly with document size — a 200-page doc is ~10× the input. Watch large uploads.
**Lovable** has its own separate pricing/quotas (not token-based) — check plan limits.
**Playwright / Apps Script / Drive:** effectively free.

---

## 7. Decisions locked

- ✅ Step 3 → Step 4 handoff: **one consolidated JSON** (Contract A).
- ✅ Only-source rule enforced via prompting on research agents.
- ✅ Merge agent output = slide plan (Contract B).
- ✅ Slide count: **user picks at upload time**.
- ✅ Final deliverable: **PDF first** (then possibly HTML-image → .pptx later as a second route).
- ✅ Design fidelity: keep deck as web → PDF (no pptx translation loss). "Same design language" was never the compromise here — PDF preserves the real look.
- ✅ Storage: Google Drive via Apps Script Web App + shared-secret token.
- ✅ Keys live in Northflank backend, never in browser.
- ✅ Error handling on merge agent: validate JSON → second-model check/regenerate → fail with retry message.
- ✅ Async pipeline with progressive status messages to the user.
- ✅ Model routing: Haiku for research/wiring, Sonnet for production merge.

---

## 8. Open items (deferred on purpose, not forgotten)

- ⚠️ **Lovable URL handoff** — how to get the deck URL programmatically (MCP vs. published link). *Prototype right after Step 4.* Biggest unknown in the project.
- ⚠️ **Which optional Contract A fields the friend commits to always providing** (`importance`, `quotes`, `data_points`, `themes`). Needs agreement.
- ⚠️ **Layout vocabulary for v1** — proposed `title / bullets / big-stat`; confirm before building the merge agent.
- ⚠️ **Large-document handling** — does a very large upload fit in the research agents' context? (Mostly friend's side; my merge agent inherits whatever they produce.)
- ⚠️ **Drive file naming** — overwrite vs. new file on re-run.
- ⚠️ **Playwright PDF sizing** — solved in principle (16:9 landscape, no margins); apply when building Step 5.5.
- ⚠️ **General error handling** beyond the merge step — for a personal project, "let it crash + read logs" is acceptable to start, but decide consciously per step.

---

## 9. Immediate next actions

**Friend:**
1. Confirm which optional Contract A fields you'll always provide.
2. Confirm your research output matches Contract A (or send me your JSON shape and I'll adapt the merge agent to yours).
3. Confirm large-doc handling / context limits on your side.

**Me:**
1. Confirm v1 layout vocabulary.
2. Build Step 4 (merge agent) with model as a config variable + JSON validation/retry.
3. Prototype the Lovable URL handoff.
4. Build the Playwright URL → PDF step and test fidelity on a real Lovable deck.
