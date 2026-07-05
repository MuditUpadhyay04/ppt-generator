"""
Shared data models for the paper -> report pipeline.

These are the contracts between stages. Every ingestion loader (pdf/docx/txt/url)
must produce a NormalizedDocument. Every agent must produce an AgentReport.
Every evaluator must produce an EvalResult.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Figure:
    """An image extracted verbatim from the source paper."""
    id: str                     # e.g. "fig-003"
    local_path: str             # path to the extracted image file on disk
    page: Optional[int]         # 1-indexed page number where it was found, if known
    caption: Optional[str]      # caption text near the figure, if we could recover one
    citation_anchor: str        # human-readable pointer back to the source, e.g.
                                 # "arxiv.org/abs/1234.5678, page 4" or "uploaded_paper.pdf, page 4"


@dataclass
class Section:
    """A structural chunk of the paper (roughly: one heading + its body text)."""
    title: str
    level: int                  # 1 = top-level section, 2 = subsection, etc.
    page_start: Optional[int]
    page_end: Optional[int]
    text: str
    anchor_id: str              # stable id used for internal cross-referencing


@dataclass
class NormalizedDocument:
    """
    Source-agnostic representation of a paper, regardless of whether it arrived
    as a PDF upload, a DOCX upload, a plain text file, or a URL (arXiv or a
    generic journal page).

    This is the single object the three writer agents consume. It intentionally
    carries enough provenance (page numbers, a citable base link/path) that every
    agent can produce precise, checkable citations rather than vague ones.
    """
    title: str
    authors: list[str]
    source_type: str            # "pdf" | "docx" | "txt" | "url_pdf" | "url_html"
    source_uri: str             # original path or URL as given by the user
    citation_base: str          # the string agents should build citations from,
                                 # e.g. an arXiv URL (supports #page=N) or a note
                                 # that this is a local upload with no public URL
    full_text: str              # concatenated plain text, reading order
    sections: list[Section] = field(default_factory=list)
    figures: list[Figure] = field(default_factory=list)
    page_count: Optional[int] = None
    metadata: dict = field(default_factory=dict)  # doi, journal, year, abstract, etc.

    def has_public_link(self) -> bool:
        return self.source_type.startswith("url")


@dataclass
class AgentReport:
    """Output of a single writer agent's pass over a NormalizedDocument."""
    persona: str                # e.g. "methodology", "findings", "context"
    model: str
    markdown: str
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    error: Optional[str] = None  # set if generation failed for this agent


@dataclass
class EvalResult:
    """Score for one AgentReport. Scoring logic itself lives in evals/."""
    persona: str
    scores: dict                # named sub-scores, e.g. {"citation_density": 0.8, ...}
    total: float
    notes: str = ""


@dataclass
class PipelineResult:
    document: NormalizedDocument
    reports: list[AgentReport]
    eval_results: list[EvalResult]
    winner: AgentReport
    output_path: Optional[str] = None
