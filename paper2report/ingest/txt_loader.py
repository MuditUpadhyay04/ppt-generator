from __future__ import annotations

import os
from paper2report.models import NormalizedDocument
from paper2report.ingest.normalize import sections_from_blocks


def load_txt(txt_path: str, citation_base: str | None = None) -> NormalizedDocument:
    with open(txt_path, "r", encoding="utf-8", errors="ignore") as f:
        raw = f.read()

    if not citation_base:
        citation_base = f"uploaded file '{os.path.basename(txt_path)}' (no public URL, no page numbers available)"

    lines = [l for l in raw.splitlines() if l.strip()]
    blocks = [(None, l) for l in lines]
    title = lines[0].strip() if lines else "Untitled Paper"
    sections = sections_from_blocks(blocks)

    return NormalizedDocument(
        title=title,
        authors=[],
        source_type="txt",
        source_uri=txt_path,
        citation_base=citation_base,
        full_text=raw,
        sections=sections,
        figures=[],
        page_count=None,
        metadata={},
    )
