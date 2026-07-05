"""
PLACEHOLDER EVALUATOR — DO NOT TREAT AS FINAL.

This exists only so the pipeline has something to select against right now.
It uses cheap, superficial heuristics (length, presence of citation markers,
whether embedded figure paths actually resolve, whether banned "Slide N:"
patterns leak in). None of this substitutes for an actual quality judgment
of the synthesis.

TODO (design together): candidates likely include an LLM-judge with an
explicit rubric (citation accuracy checked against the source text,
coverage of the paper's key claims, absence of hallucinated figures/numbers,
presentation-readiness), and/or automated citation verification that
re-fetches the cited page/section and confirms the claim is actually there.
"""
from __future__ import annotations

import re
import os

from paper2report.evals.base import Evaluator
from paper2report.models import AgentReport, NormalizedDocument, EvalResult

_CITATION_RE = re.compile(r"\(Source:.*?\)", re.IGNORECASE)
_SLIDE_LEAK_RE = re.compile(r"^\s*#*\s*Slide\s*\d+", re.IGNORECASE | re.MULTILINE)
_IMAGE_RE = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")


class PlaceholderEvaluator(Evaluator):
    def score(self, report: AgentReport, document: NormalizedDocument) -> EvalResult:
        md = report.markdown
        scores: dict[str, float] = {}

        word_count = len(md.split())
        scores["length_adequacy"] = min(word_count / 1200, 1.0)  # rough floor, not a target

        citation_count = len(_CITATION_RE.findall(md))
        scores["citation_density"] = min(citation_count / 8, 1.0)

        scores["no_slide_structure_leak"] = 0.0 if _SLIDE_LEAK_RE.search(md) else 1.0

        image_paths = _IMAGE_RE.findall(md)
        if image_paths:
            valid = sum(1 for p in image_paths if os.path.isfile(p))
            scores["figure_validity"] = valid / len(image_paths)
        else:
            scores["figure_validity"] = 1.0  # no images used is not a penalty

        scores["has_bibliography"] = 1.0 if "bibliograph" in md.lower() else 0.0

        total = sum(scores.values()) / len(scores)
        return EvalResult(
            persona=report.persona,
            scores=scores,
            total=round(total, 3),
            notes="PLACEHOLDER heuristic score — not a substitute for real quality evaluation.",
        )
