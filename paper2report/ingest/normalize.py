"""
Shared heuristics for turning raw per-page/per-paragraph text into Sections.

Every loader ends up producing (a) a page- or block-indexed text stream and
(b) a flat full_text string. This module turns (a) into a list[Section] using
heading heuristics, since PDFs and most journal HTML have no explicit
structural markup we can rely on uniformly.
"""
from __future__ import annotations

import re
from paper2report.models import Section

# Section names that appear, in roughly this order, in the overwhelming
# majority of academic papers. Used only as a *hint* to bias heading
# detection, not a hard requirement.
COMMON_HEADINGS = [
    "abstract", "introduction", "background", "related work", "motivation",
    "methodology", "methods", "materials and methods", "experimental setup",
    "approach", "model", "results", "findings", "evaluation", "experiments",
    "discussion", "limitations", "conclusion", "conclusions",
    "future work", "acknowledgments", "acknowledgements", "references",
    "appendix",
]

_NUMBERED_HEADING_RE = re.compile(
    r"^\s*(\d{1,2}(?:\.\d{1,2})*)\.?\s+([A-Z][A-Za-z0-9 \-:,'/&]{2,80})\s*$"
)
_ALLCAPS_HEADING_RE = re.compile(r"^\s*([A-Z][A-Z0-9 \-:,'/&]{2,60})\s*$")


def _heading_level(numbering: str | None) -> int:
    if not numbering:
        return 1
    return numbering.count(".") + 1


def looks_like_heading(line: str) -> tuple[bool, int, str]:
    """Return (is_heading, level, cleaned_title) for a single line of text."""
    stripped = line.strip()
    if not stripped or len(stripped) > 90:
        return False, 0, ""

    m = _NUMBERED_HEADING_RE.match(stripped)
    if m:
        return True, _heading_level(m.group(1)), m.group(2).strip()

    lowered = stripped.lower().strip(" .:")
    if lowered in COMMON_HEADINGS:
        return True, 1, stripped.strip(" .:").title()

    m = _ALLCAPS_HEADING_RE.match(stripped)
    if m and len(stripped.split()) <= 8 and any(c.isalpha() for c in stripped):
        return True, 1, stripped.title()

    return False, 0, ""


def sections_from_pages(pages: dict[int, str]) -> list[Section]:
    """
    Walk page-indexed text top to bottom, splitting into Sections wherever a
    heading-like line is found. Falls back to a single "Full Text" section if
    no headings are detected at all (common with dense two-column PDFs where
    layout extraction mangles headings).
    """
    sections: list[Section] = []
    current_title = "Preamble"
    current_level = 1
    current_start_page = min(pages) if pages else None
    buf: list[str] = []
    anchor_counter = 0

    def flush(end_page: int | None):
        nonlocal buf, anchor_counter
        text = "\n".join(buf).strip()
        if text:
            anchor_counter += 1
            sections.append(Section(
                title=current_title,
                level=current_level,
                page_start=current_start_page,
                page_end=end_page,
                text=text,
                anchor_id=f"sec-{anchor_counter:03d}",
            ))
        buf = []

    for page_num in sorted(pages):
        for line in pages[page_num].splitlines():
            is_heading, level, title = looks_like_heading(line)
            if is_heading:
                flush(page_num)
                current_title = title
                current_level = level
                current_start_page = page_num
            else:
                buf.append(line)
    flush(max(pages) if pages else None)

    if len(sections) <= 1:
        full = "\n\n".join(pages[p] for p in sorted(pages))
        return [Section(
            title="Full Text",
            level=1,
            page_start=min(pages) if pages else None,
            page_end=max(pages) if pages else None,
            text=full,
            anchor_id="sec-001",
        )]

    return sections


def sections_from_blocks(blocks: list[tuple[str | None, str]]) -> list[Section]:
    """
    Variant for sources with no page concept (DOCX paragraphs, HTML nodes).
    `blocks` is a list of (heading_style_or_None, text) pairs already tagged
    by the caller (e.g. from python-docx paragraph.style.name).
    """
    sections: list[Section] = []
    current_title = "Preamble"
    current_level = 1
    buf: list[str] = []
    anchor_counter = 0

    def flush():
        nonlocal buf, anchor_counter
        text = "\n".join(buf).strip()
        if text:
            anchor_counter += 1
            sections.append(Section(
                title=current_title,
                level=current_level,
                page_start=None,
                page_end=None,
                text=text,
                anchor_id=f"sec-{anchor_counter:03d}",
            ))
        buf = []

    for style, text in blocks:
        if style:
            flush()
            current_title = text.strip() or "Untitled Section"
            current_level = style
        else:
            is_heading, level, title = looks_like_heading(text)
            if is_heading:
                flush()
                current_title = title
                current_level = level
            else:
                buf.append(text)
    flush()

    if not sections:
        full = "\n\n".join(t for _, t in blocks)
        sections = [Section("Full Text", 1, None, None, full, "sec-001")]

    return sections
