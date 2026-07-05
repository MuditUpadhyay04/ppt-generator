"""
Evaluator interface.

This is deliberately a thin contract. The real scoring approach (rubric-based
LLM-judge, citation-verification against the source, presentation-readiness
scoring, etc.) is a separate design conversation — see PlaceholderEvaluator
in scorer.py for the temporary stand-in used to keep the pipeline runnable
end-to-end in the meantime.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from paper2report.models import AgentReport, NormalizedDocument, EvalResult


class Evaluator(ABC):
    @abstractmethod
    def score(self, report: AgentReport, document: NormalizedDocument) -> EvalResult:
        ...

    def score_all(self, reports: list[AgentReport], document: NormalizedDocument) -> list[EvalResult]:
        return [self.score(r, document) for r in reports if not r.error]
