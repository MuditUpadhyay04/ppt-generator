from __future__ import annotations

import argparse
import os
import shutil
import sys

from paper2report.ingest.loader import load_source
from paper2report.agents.generate import generate_all, DEFAULT_MODEL
from paper2report.evals.scorer import PlaceholderEvaluator
from paper2report.select import pick_best


def run(input_str: str, output_dir: str, model: str = DEFAULT_MODEL, keep_all: bool = False) -> str:
    workdir = os.path.join(output_dir, "_work")
    os.makedirs(workdir, exist_ok=True)

    print(f"[1/4] Ingesting source: {input_str}")
    document = load_source(input_str, workdir)
    print(f"      -> '{document.title}' | {len(document.sections)} sections | "
          f"{len(document.figures)} figures extracted | source_type={document.source_type}")

    print(f"[2/4] Running 3 parallel writer agents (model={model})...")
    reports = generate_all(document, model=model)
    for r in reports:
        status = "FAILED: " + r.error if r.error else f"ok ({r.output_tokens} output tokens)"
        print(f"      - {r.persona}: {status}")

    print("[3/4] Scoring candidates (PLACEHOLDER evaluator — see evals/scorer.py)...")
    evaluator = PlaceholderEvaluator()
    eval_results = evaluator.score_all(reports, document)
    for e in eval_results:
        print(f"      - {e.persona}: total={e.total} | {e.scores}")

    winner = pick_best(reports, eval_results)
    print(f"[4/4] Selected winner: {winner.persona}")

    # Move figures out of the scratch workdir into the final output dir so
    # the report's relative image links keep working wherever it's read from.
    final_figures_dir = os.path.join(output_dir, "figures")
    src_figures_dir = os.path.join(workdir, "figures")
    if os.path.isdir(src_figures_dir):
        os.makedirs(final_figures_dir, exist_ok=True)
        for fname in os.listdir(src_figures_dir):
            shutil.copy(os.path.join(src_figures_dir, fname), os.path.join(final_figures_dir, fname))
        # rewrite image paths in the winning markdown to point at the new location
        winner.markdown = winner.markdown.replace(src_figures_dir, final_figures_dir)

    output_path = os.path.join(output_dir, "report.md")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(winner.markdown)

    if keep_all:
        for r in reports:
            if r.error:
                continue
            draft_path = os.path.join(output_dir, f"draft_{r.persona}.md")
            content = r.markdown.replace(src_figures_dir, final_figures_dir) if os.path.isdir(src_figures_dir) else r.markdown
            with open(draft_path, "w", encoding="utf-8") as f:
                f.write(content)

    if not keep_all:
        shutil.rmtree(workdir, ignore_errors=True)

    print(f"\nReport written to: {output_path}")
    return output_path


def main():
    parser = argparse.ArgumentParser(
        description="Turn an academic/medical paper into a presentation-ready synthesis report (markdown)."
    )
    parser.add_argument("input", help="Path to a .pdf/.docx/.txt file, or a URL (arXiv or direct paper link).")
    parser.add_argument("-o", "--output-dir", default="./p2r_output", help="Directory to write report.md + figures/ into.")
    parser.add_argument("-m", "--model", default=DEFAULT_MODEL, help="Anthropic model to use for the writer agents.")
    parser.add_argument("--keep-all", action="store_true", help="Also save the two non-winning drafts and eval scores for inspection.")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)
    try:
        run(args.input, args.output_dir, model=args.model, keep_all=args.keep_all)
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
