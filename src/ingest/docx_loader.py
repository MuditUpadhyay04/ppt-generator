from __future__ import annotations

import os
import re
from docx import Document
from docx.document import Document as _DocType

from paper2report.models import NormalizedDocument, Figure
from paper2report.ingest.normalize import sections_from_blocks

_HEADING_STYLE_RE = re.compile(r"Heading\s*(\d)", re.IGNORECASE)


def _heading_level_from_style(style_name: str) -> int | None:
    m = _HEADING_STYLE_RE.search(style_name or "")
    return int(m.group(1)) if m else None


def _extract_images(docx_path: str, image_dir: str, citation_base: str) -> list[Figure]:
    os.makedirs(image_dir, exist_ok=True)
    figures: list[Figure] = []
    doc = Document(docx_path)
    fig_counter = 0
    for rel in doc.part.rels.values():
        if "image" in rel.reltype:
            try:
                blob = rel.target_part.blob
                if len(blob) < 3000:
                    continue
                fig_counter += 1
                ext = rel.target_part.content_type.split("/")[-1]
                ext = "png" if ext not in ("png", "jpeg", "jpg", "gif") else ext
                out_path = os.path.join(image_dir, f"fig-{fig_counter:03d}.{ext}")
                with open(out_path, "wb") as f:
                    f.write(blob)
                figures.append(Figure(
                    id=f"fig-{fig_counter:03d}",
                    local_path=out_path,
                    page=None,
                    caption=None,
                    citation_anchor=f"{citation_base} (embedded figure, no page number available)",
                ))
            except Exception:
                continue
    return figures


def load_docx(docx_path: str, image_dir: str, citation_base: str | None = None) -> NormalizedDocument:
    doc: _DocType = Document(docx_path)

    if not citation_base:
        citation_base = f"uploaded file '{os.path.basename(docx_path)}' (no public URL available)"

    blocks: list[tuple[str | int | None, str]] = []
    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        level = _heading_level_from_style(para.style.name if para.style else "")
        blocks.append((level, text))

    full_text = "\n".join(t for _, t in blocks)
    title = blocks[0][1] if blocks else "Untitled Paper"
    sections = sections_from_blocks(blocks)
    figures = _extract_images(docx_path, image_dir, citation_base)

    return NormalizedDocument(
        title=title,
        authors=[],
        source_type="docx",
        source_uri=docx_path,
        citation_base=citation_base,
        full_text=full_text,
        sections=sections,
        figures=figures,
        page_count=None,
        metadata={},
    )
