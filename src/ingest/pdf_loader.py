from __future__ import annotations

import os
import re
import pdfplumber
import fitz  # PyMuPDF

from paper2report.models import NormalizedDocument, Figure
from paper2report.ingest.normalize import sections_from_pages

_FIGURE_CAPTION_RE = re.compile(r"(Fig(?:ure)?\.?\s*\d+[:.]?\s*.{0,200})", re.IGNORECASE)
_MIN_IMAGE_BYTES = 3000  # filter out tiny masks/decorative artifacts


def _guess_title_and_authors(first_page_text: str) -> tuple[str, list[str]]:
    lines = [l.strip() for l in first_page_text.splitlines() if l.strip()]
    title = lines[0] if lines else "Untitled Paper"
    # Very rough author heuristic: a short line in the first few lines that
    # contains commas/"and" and no sentence-ending punctuation.
    authors: list[str] = []
    for line in lines[1:6]:
        if len(line) < 120 and ("," in line or " and " in line.lower()) and not line.endswith("."):
            authors = [a.strip() for a in re.split(r",| and ", line) if a.strip()]
            break
    return title, authors


def _extract_figures(pdf_path: str, pages_text: dict[int, str], image_dir: str,
                      citation_base: str) -> list[Figure]:
    os.makedirs(image_dir, exist_ok=True)
    figures: list[Figure] = []
    doc = fitz.open(pdf_path)
    fig_counter = 0

    for page_index in range(len(doc)):
        page_num = page_index + 1
        page = doc[page_index]
        page_text = pages_text.get(page_num, "")
        captions_on_page = _FIGURE_CAPTION_RE.findall(page_text)

        for img in page.get_images(full=True):
            xref = img[0]
            try:
                pix = fitz.Pixmap(doc, xref)
                if pix.n - pix.alpha > 3:
                    pix = fitz.Pixmap(fitz.csRGB, pix)
                if pix.width * pix.height < 40 * 40:
                    continue  # icon / decoration
                fig_counter += 1
                out_path = os.path.join(image_dir, f"fig-{fig_counter:03d}.png")
                pix.save(out_path)
                if os.path.getsize(out_path) < _MIN_IMAGE_BYTES:
                    os.remove(out_path)
                    fig_counter -= 1
                    continue
                caption = captions_on_page[0] if captions_on_page else None
                figures.append(Figure(
                    id=f"fig-{fig_counter:03d}",
                    local_path=out_path,
                    page=page_num,
                    caption=caption,
                    citation_anchor=f"{citation_base}, page {page_num}",
                ))
            except Exception:
                continue
    doc.close()
    return figures


def load_pdf(pdf_path: str, image_dir: str, citation_base: str | None = None) -> NormalizedDocument:
    """
    citation_base: how agents should cite this document, e.g. an arXiv URL.
    If None, falls back to the local filename with a note that no public
    link is available (report writers must then cite by page/section only).
    """
    pages_text: dict[int, str] = {}
    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages, start=1):
            pages_text[i] = page.extract_text() or ""

    if not citation_base:
        citation_base = f"uploaded file '{os.path.basename(pdf_path)}' (no public URL available)"

    full_text = "\n\n".join(pages_text[p] for p in sorted(pages_text))
    title, authors = _guess_title_and_authors(pages_text.get(1, ""))
    sections = sections_from_pages(pages_text)
    figures = _extract_figures(pdf_path, pages_text, image_dir, citation_base)

    return NormalizedDocument(
        title=title,
        authors=authors,
        source_type="pdf",
        source_uri=pdf_path,
        citation_base=citation_base,
        full_text=full_text,
        sections=sections,
        figures=figures,
        page_count=len(pages_text),
        metadata={},
    )
