from __future__ import annotations

import os
import concurrent.futures as cf

import anthropic

from paper2report.models import NormalizedDocument, AgentReport
from paper2report.agents.personas import PERSONAS, REPORT_FORMAT_SPEC

DEFAULT_MODEL = "claude-sonnet-4-6"

# Rough safety valve: if the paper's text is enormous, truncate with a clear
# marker rather than silently blowing the context window. Real long-document
# handling (map-reduce chunking) is a TODO — flagged in README, not solved here.
_MAX_CHARS = 350_000


def _figure_manifest(document: NormalizedDocument) -> str:
    if not document.figures:
        return "(No figures were extracted from this source. Do not reference or embed any images.)"
    lines = ["Figures extracted from the source (use ONLY these — never invent others):"]
    for fig in document.figures:
        cap = fig.caption or "(no caption recovered)"
        lines.append(f"- id={fig.id} | path={fig.local_path} | page={fig.page} | caption: {cap}")
    return "\n".join(lines)


def _document_body(document: NormalizedDocument) -> str:
    text = document.full_text
    truncated_note = ""
    if len(text) > _MAX_CHARS:
        text = text[:_MAX_CHARS]
        truncated_note = "\n\n[NOTE: source text was truncated for length — treat as incomplete.]"

    section_outline = "\n".join(
        f"{'  ' * (s.level - 1)}- {s.title} (page {s.page_start}-{s.page_end})"
        for s in document.sections
    )

    return f"""
PAPER TITLE: {document.title}
AUTHORS: {', '.join(document.authors) if document.authors else '(not recovered)'}
CITATION BASE (use this exact string as the basis for every citation): {document.citation_base}

DETECTED SECTION OUTLINE:
{section_outline}

{_figure_manifest(document)}

FULL SOURCE TEXT (reading order):
---
{text}{truncated_note}
---
""".strip()


def build_prompt(document: NormalizedDocument, persona_key: str) -> tuple[str, str]:
    persona = PERSONAS[persona_key]
    system = (
        f"You are acting as: {persona['label']}.\n"
        f"{persona['angle']}\n\n"
        f"{REPORT_FORMAT_SPEC}"
    )
    user = _document_body(document)
    return system, user


def generate_report(document: NormalizedDocument, persona_key: str,
                     model: str = DEFAULT_MODEL, client: anthropic.Anthropic | None = None) -> AgentReport:
    client = client or anthropic.Anthropic()
    system, user = build_prompt(document, persona_key)
    try:
        resp = client.messages.create(
            model=model,
            max_tokens=8000,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        text = "".join(block.text for block in resp.content if block.type == "text")
        return AgentReport(
            persona=persona_key,
            model=model,
            markdown=text,
            input_tokens=resp.usage.input_tokens,
            output_tokens=resp.usage.output_tokens,
        )
    except Exception as e:
        return AgentReport(persona=persona_key, model=model, markdown="", error=str(e))


def generate_all(document: NormalizedDocument, model: str = DEFAULT_MODEL) -> list[AgentReport]:
    """Runs all three persona agents in parallel (I/O-bound API calls -> threads are fine)."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise RuntimeError(
            "ANTHROPIC_API_KEY is not set. Export it before running the pipeline, "
            "e.g. `export ANTHROPIC_API_KEY=sk-ant-...`"
        )
    client = anthropic.Anthropic()
    reports: list[AgentReport] = []
    with cf.ThreadPoolExecutor(max_workers=len(PERSONAS)) as ex:
        futures = {
            ex.submit(generate_report, document, key, model, client): key
            for key in PERSONAS
        }
        for fut in cf.as_completed(futures):
            reports.append(fut.result())
    # keep a stable order (methodology, findings, context) regardless of completion order
    order = list(PERSONAS.keys())
    reports.sort(key=lambda r: order.index(r.persona))
    return reports
