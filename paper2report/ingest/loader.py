from __future__ import annotations

import os
from paper2report.models import NormalizedDocument
from paper2report.ingest.pdf_loader import load_pdf
from paper2report.ingest.docx_loader import load_docx
from paper2report.ingest.txt_loader import load_txt
from paper2report.ingest.web_loader import load_url


def is_url(s: str) -> bool:
    return s.strip().lower().startswith(("http://", "https://"))


def load_source(input_str: str, workdir: str) -> NormalizedDocument:
    """
    Single entry point for stage 1. Accepts:
      - a local path to a .pdf / .docx / .txt file
      - a URL (arXiv abs/pdf link, a direct PDF link, or a generic journal
        article page)

    Returns a NormalizedDocument — the source-agnostic representation that
    every downstream agent consumes identically, regardless of how the
    content arrived.
    """
    image_dir = os.path.join(workdir, "figures")
    os.makedirs(image_dir, exist_ok=True)

    if is_url(input_str):
        return load_url(input_str, image_dir, workdir)

    if not os.path.isfile(input_str):
        raise FileNotFoundError(f"No such file: {input_str}")

    ext = os.path.splitext(input_str)[1].lower()
    if ext == ".pdf":
        return load_pdf(input_str, image_dir)
    if ext in (".docx", ".doc"):
        if ext == ".doc":
            raise ValueError(".doc (legacy Word format) is not supported — please convert to .docx")
        return load_docx(input_str, image_dir)
    if ext in (".txt", ".md"):
        return load_txt(input_str)

    raise ValueError(f"Unsupported file type: {ext}")
