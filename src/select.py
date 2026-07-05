from __future__ import annotations

from paper2report.models import AgentReport, EvalResult


def pick_best(reports: list[AgentReport], eval_results: list[EvalResult]) -> AgentReport:
    scores_by_persona = {e.persona: e.total for e in eval_results}
    valid_reports = [r for r in reports if not r.error]
    if not valid_reports:
        raise RuntimeError("All three agents failed to generate a report: " +
                            "; ".join(f"{r.persona}: {r.error}" for r in reports))
    return max(valid_reports, key=lambda r: scores_by_persona.get(r.persona, -1))
