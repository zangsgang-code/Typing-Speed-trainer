"""Regenerate the documentation files from the code: python -m scripts.build_docs

- docs/architecture.html  (the same page as /architecture, standalone)
- docs/pipeline.md        (the Mermaid diagram and the stage table)
"""

import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS_DIR = os.path.join(BASE_DIR, "docs")


def render_architecture(app):
    from flask import render_template

    from trainer.pages import architecture_context

    with app.test_request_context("/architecture"):
        return render_template("architecture.html", **architecture_context(standalone=True))


def render_pipeline_markdown():
    from pipeline.diagram import MERMAID, STAGE_DESCRIPTIONS

    lines = [
        "# TypeTrack processing pipeline",
        "",
        "Practice passages go through five stages before students can type them.",
        "Each stage is a class in `pipeline/` that overrides `PipelineStage.run()`;",
        "`pipeline/run.py` runs them in order and logs records in, records out,",
        "rejected rows and run time (database tables `pipeline_runs`, `pipeline_stages`,",
        "`pipeline_rejects`, plus `data/processed/pipeline.log`, `last_run.json` and `rejects.csv`).",
        "",
        "```mermaid",
        MERMAID,
        "```",
        "",
        "| # | Stage | What it does | Input | Output |",
        "|---|---|---|---|---|",
    ]
    for number, (name, what, source, result) in enumerate(STAGE_DESCRIPTIONS, start=1):
        lines.append(f"| {number} | {name} | {what} | {source} | {result} |")
    lines += [
        "",
        "## Run it",
        "",
        "```",
        "python -m pipeline.run                        # data/raw/passages.csv",
        "python -m pipeline.run --source json          # data/raw/passages.json",
        "python -m pipeline.run --source quotes        # ZenQuotes API",
        "python -m pipeline.run --dry-run              # run every stage, save nothing",
        "```",
        "",
        "Instructors can also run it from the **Pipeline** page (`/pipeline`), upload their own CSV there,",
        "or call `POST /api/pipeline/runs`. The page shows each stage of the last run with its status,",
        "records in and out, rejected rows and run time.",
        "",
    ]
    return "\n".join(lines)


def main():
    sys.path.insert(0, BASE_DIR)
    from trainer import create_app

    app = create_app(overrides={"SEED_SAMPLE_DATA": False})
    os.makedirs(DOCS_DIR, exist_ok=True)
    with open(os.path.join(DOCS_DIR, "architecture.html"), "w", encoding="utf-8") as handle:
        handle.write(render_architecture(app))
    with open(os.path.join(DOCS_DIR, "pipeline.md"), "w", encoding="utf-8") as handle:
        handle.write(render_pipeline_markdown())
    print("Wrote docs/architecture.html and docs/pipeline.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
