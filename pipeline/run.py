"""Run the processing pipeline: Acquire -> Validate -> Clean -> Process -> Store.

From the command line:
    python -m pipeline.run                       (the sample CSV in data/raw/)
    python -m pipeline.run --source json --path data/raw/passages.json
    python -m pipeline.run --source quotes       (ZenQuotes API)
    python -m pipeline.run --dry-run             (check only, save nothing)
"""

import argparse
import csv
import logging
import os
import sys
import time
from datetime import datetime, timezone

from models import PipelineReport, StageReport

from .acquire import AcquireStage
from .base import PipelineContext
from .clean import CleanStage
from .errors import PipelineError
from .process import ProcessStage
from .sources import CsvSource, JsonSource, ZenQuotesSource
from .store import StoreStage
from .validate import ValidateStage

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE_CSV = os.path.join(BASE_DIR, "data", "raw", "passages.csv")
SAMPLE_JSON = os.path.join(BASE_DIR, "data", "raw", "passages.json")
DEFAULT_OUTPUT_DIR = os.path.join(BASE_DIR, "data", "processed")
STAGE_NAMES = ("Acquire", "Validate", "Clean", "Process", "Store")

logger = logging.getLogger("typetrack.pipeline")


def build_stages(source):
    return [AcquireStage(source), ValidateStage(), CleanStage(), ProcessStage(), StoreStage()]


def load_existing(db):
    from models import Passage

    existing = []
    for row in db.execute("SELECT title, content FROM texts").fetchall():
        existing.append((row["title"], Passage(row["title"], row["content"]).word_tuple()))
    return existing


def _setup_file_logging(output_dir):
    os.makedirs(output_dir, exist_ok=True)
    log_path = os.path.join(output_dir, "pipeline.log")
    if not any(getattr(handler, "baseFilename", None) == log_path for handler in logger.handlers):
        handler = logging.FileHandler(log_path, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)


def run_pipeline(source, db, triggered_by=None, dry_run=False, output_dir=None):
    output_dir = output_dir or DEFAULT_OUTPUT_DIR
    _setup_file_logging(output_dir)
    report = PipelineReport(source.describe(), dry_run=dry_run)
    report.started_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    context = PipelineContext(db=db, triggered_by=triggered_by, existing=load_existing(db), dry_run=dry_run)
    started = time.perf_counter()
    records = None
    stages = build_stages(source)
    failed = False

    for stage in stages:
        if failed:
            report.add(StageReport(name=stage.name, status="skipped", message="Skipped because an earlier stage failed."))
            continue
        stage_report = None
        try:
            records, stage_report = stage.execute(records, context)
        except PipelineError as error:
            stage_report = StageReport(
                name=stage.name,
                status="failed",
                records_in=len(records) if records is not None else 0,
                message=str(error),
            )
            failed = True
        else:
            if stage_report.rejected:
                stage_report.message = f"{len(stage_report.rejected)} row(s) rejected"
        finally:
            if stage_report is not None:
                report.add(stage_report)
                logger.info(
                    "run=%s stage=%s status=%s in=%s out=%s rejected=%s ms=%s %s",
                    report.source, stage_report.name, stage_report.status, stage_report.records_in,
                    stage_report.records_out, stage_report.rejected_count, stage_report.duration_ms,
                    stage_report.message,
                )

    report.duration_ms = (time.perf_counter() - started) * 1000
    save_run(db, report, triggered_by)
    write_outputs(report, output_dir)
    return report


def save_run(db, report, triggered_by):
    try:
        cursor = db.execute(
            "INSERT INTO pipeline_runs (source, status, records_in, records_out, rejected, started_at, "
            "duration_ms, triggered_by, dry_run) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                report.source, report.status, report.records_in, report.records_out, len(report.rejected),
                report.started_at, round(report.duration_ms, 1), triggered_by, int(report.dry_run),
            ),
        )
        report.run_id = cursor.lastrowid
        for position, stage in enumerate(report.stages, start=1):
            db.execute(
                "INSERT INTO pipeline_stages (run_id, position, name, status, records_in, records_out, "
                "rejected, duration_ms, message) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    report.run_id, position, stage.name, stage.status, stage.records_in, stage.records_out,
                    stage.rejected_count, stage.duration_ms, stage.message,
                ),
            )
        db.executemany(
            "INSERT INTO pipeline_rejects (run_id, stage, row_number, title, reason) VALUES (?, ?, ?, ?, ?)",
            [(report.run_id, row["stage"], row["row"], row["title"], row["reason"]) for row in report.rejected],
        )
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Could not save the pipeline run log")
        raise


def write_outputs(report, output_dir):
    try:
        report.write_json(os.path.join(output_dir, "last_run.json"))
        with open(os.path.join(output_dir, "rejects.csv"), "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=["stage", "row", "title", "reason"])
            writer.writeheader()
            writer.writerows(report.rejected)
    except OSError:
        logger.exception("Could not write the pipeline report files")


def make_source(kind, path=None, quotes_service=None, limit=20):
    if kind == "csv":
        return CsvSource(path or SAMPLE_CSV)
    if kind == "json":
        return JsonSource(path or SAMPLE_JSON)
    if kind == "quotes":
        if quotes_service is None:
            from services import get_quotes_service

            quotes_service = get_quotes_service()
        return ZenQuotesSource(quotes_service, limit=limit)
    raise ValueError(f"Unknown source: {kind}")


def format_report(report):
    lines = [f"Pipeline run #{report.run_id} from {report.source}: {report.status.upper()}"]
    lines.append(f"{'Stage':<10}{'Status':<10}{'In':>5}{'Out':>6}{'Rejected':>10}{'ms':>9}")
    for stage in report.stages:
        lines.append(
            f"{stage.name:<10}{stage.status:<10}{stage.records_in:>5}{stage.records_out:>6}"
            f"{stage.rejected_count:>10}{stage.duration_ms:>9.1f}"
        )
    for row in report.rejected:
        lines.append(f"  rejected row {row['row']} ({row['stage']}): {row['reason']}")
    if report.dry_run:
        lines.append("Dry run: nothing was saved.")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run the TypeTrack passage pipeline.")
    parser.add_argument("--source", choices=("csv", "json", "quotes"), default="csv")
    parser.add_argument("--path", help="Input file for the csv or json source.")
    parser.add_argument("--limit", type=int, default=20, help="How many quotes to request.")
    parser.add_argument("--dry-run", action="store_true", help="Run every stage but do not save passages.")
    args = parser.parse_args(argv)

    from trainer import create_app
    from trainer.db import get_db

    app = create_app()
    with app.app_context():
        source = make_source(args.source, args.path, limit=args.limit)
        report = run_pipeline(
            source, get_db(), dry_run=args.dry_run, output_dir=app.config.get("PIPELINE_OUTPUT_DIR")
        )
    print(format_report(report))
    return 0 if report.status == "done" else 1


if __name__ == "__main__":
    sys.exit(main())
