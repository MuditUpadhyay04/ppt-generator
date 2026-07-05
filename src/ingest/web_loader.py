from __future__ import annotations

import os
import re
import requests
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup

from paper2report.models import NormalizedDocument, Figure
from paper2report.ingest.normalize import sections_from_blocks
from paper2report.ingest.pdf_loader import load_pdf

_HEADERS = {"User-Agent": "Mozilla/5.0 (paper2report research tool)"}
_ARXIV_RE = re.compile(r"arxiv\.org/(abs|pdf)/([\w.\-/]+?)(v\d+)?(\.pdf)?/?$", re.IGNORECASE)
_MIN_IMAGE_BYTES = 3000
_NOISE_TAGS = ["script", "style", "nav", "footer", "header", "aside", "form", "noscript"]


def _resolve_arxiv(url: str) -> tuple[str, str]:
    """Return (pdf_download_url, citable_pdf_url) for any arXiv abs/pdf link."""
    m = _ARXIV_RE.search(url)
    if not m:
        raise ValueError("not an arxiv URL")
    arxiv_id = m.group(2)
    pdf_url = f"https://arxiv.org/pdf/{arxiv_id}"
    return pdf_url, pdf_url  # arXiv PDF URLs support #page=N fragments


def _download(url: str, dest_path: str, timeout: int = 30) -> None:
    resp = requests.get(url, headers=_HEADERS, timeout=timeout)
    resp.raise_for_status()
    with open(dest_path, "wb") as f:
        f.write(resp.content)


def _load_generic_html(url: str, image_dir: str, workdir: str) -> NormalizedDocument:
    resp = requests.get(url, headers=_HEADERS, timeout=30)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "lxml")

    for tag in soup(_NOISE_TAGS):
        tag.decompose()

    title_tag = soup.find("h1") or soup.find("title")
    title = title_tag.get_text(strip=True) if title_tag else "Untitled Paper"

    main = soup.find("article") or soup.find("main") or soup.body or soup

    blocks: list[tuple[int | None, str]] = []
    figures: list[Figure] = []
    os.makedirs(image_dir, exist_ok=True)
    fig_counter = 0

    for el in main.find_all(["h1", "h2", "h3", "h4", "p", "figure", "img"]):
        if el.name in ("h1", "h2", "h3", "h4"):
            text = el.get_text(strip=True)
            if text:
                blocks.append((int(el.name[1]), text))
        elif el.name == "p":
            text = el.get_text(strip=True)
            if text:
                blocks.append((None, text))
        elif el.name in ("figure", "img"):
            img_tag = el if el.name == "img" else el.find("img")
            if not img_tag or not img_tag.get("src"):
                continue
            img_url = urljoin(url, img_tag["src"])
            caption_tag = el.find("figcaption") if el.name == "figure" else None
            caption = caption_tag.get_text(strip=True) if caption_tag else img_tag.get("alt")
            try:
                r = requests.get(img_url, headers=_HEADERS, timeout=15)
                r.raise_for_status()
                if len(r.content) < _MIN_IMAGE_BYTES:
                    continue
                fig_counter += 1
                ext = os.path.splitext(urlparse(img_url).path)[1].lstrip(".") or "png"
                out_path = os.path.join(image_dir, f"fig-{fig_counter:03d}.{ext}")
                with open(out_path, "wb") as f:
                    f.write(r.content)
                figures.append(Figure(
                    id=f"fig-{fig_counter:03d}",
                    local_path=out_path,
                    page=None,
                    caption=caption,
                    citation_anchor=f"{url} (figure near heading context; no page numbers in HTML source)",
                ))
            except Exception:
                continue

    full_text = "\n".join(t for _, t in blocks)
    sections = sections_from_blocks(blocks)

    return NormalizedDocument(
        title=title,
        authors=[],
        source_type="url_html",
        source_uri=url,
        citation_base=f"{url} (HTML source; cite by section heading, not page number)",
        full_text=full_text,
        sections=sections,
        figures=figures,
        page_count=None,
        metadata={},
    )


def load_url(url: str, image_dir: str, workdir: str) -> NormalizedDocument:
    """
    Dispatches based on the URL:
      - arXiv abs/pdf links -> download PDF, run through the PDF loader,
        citation_base becomes the canonical arXiv PDF URL (page-anchorable).
      - Any other link that serves a PDF (checked via content-type) -> same
        PDF path, citation_base is the URL itself.
      - Otherwise -> generic HTML article scraping.
    """
    if _ARXIV_RE.search(url):
        pdf_url, citation_base = _resolve_arxiv(url)
        local_pdf = os.path.join(workdir, "source.pdf")
        _download(pdf_url, local_pdf)
        doc = load_pdf(local_pdf, image_dir, citation_base=citation_base)
        doc.source_type = "url_pdf"
        doc.source_uri = url
        return doc

    head = requests.head(url, headers=_HEADERS, timeout=15, allow_redirects=True)
    content_type = head.headers.get("Content-Type", "")
    if "pdf" in content_type.lower():
        local_pdf = os.path.join(workdir, "source.pdf")
        _download(url, local_pdf)
        doc = load_pdf(local_pdf, image_dir, citation_base=url)
        doc.source_type = "url_pdf"
        doc.source_uri = url
        return doc

    return _load_generic_html(url, image_dir, workdir)
