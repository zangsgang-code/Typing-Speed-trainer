import json
import os

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, send_file, url_for

from pipeline.diagram import MERMAID, STAGE_DESCRIPTIONS
from services import ATTRIBUTION_URL, get_quotes_service

from . import queries
from .auth import instructor_required, login_required
from .db import get_db

bp = Blueprint("pages", __name__)

MAX_UPLOAD_BYTES = 1024 * 1024
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@bp.route("/pipeline")
@login_required
def pipeline():
    runs = queries.pipeline_runs(15)
    run_id = request.args.get("run", type=int) or queries.latest_pipeline_run_id()
    run, stages, rejects = queries.pipeline_run(run_id) if run_id else (None, [], [])
    return render_template(
        "pipeline.html",
        runs=runs,
        run=run,
        stages=stages,
        rejects=rejects,
        mermaid=MERMAID,
        descriptions=STAGE_DESCRIPTIONS,
        attribution_url=ATTRIBUTION_URL,
    )


@bp.route("/pipeline/run", methods=["POST"])
@instructor_required
def run_pipeline_page():
    from pipeline.run import make_source, run_pipeline
    from pipeline.sources import CsvSource

    kind = request.form.get("source", "sample")
    dry_run = request.form.get("dry_run") == "1"
    if kind == "sample":
        source = make_source("csv")
    elif kind == "quotes":
        source = make_source("quotes", quotes_service=get_quotes_service(), limit=20)
    elif kind == "upload":
        upload = request.files.get("csv_file")
        if upload is None or not upload.filename:
            flash("Choose a CSV file to upload.", "warning")
            return redirect(url_for("pages.pipeline"))
        if not upload.filename.lower().endswith(".csv"):
            flash("Only .csv files can be uploaded.", "warning")
            return redirect(url_for("pages.pipeline"))
        data = upload.read(MAX_UPLOAD_BYTES + 1)
        if len(data) > MAX_UPLOAD_BYTES:
            flash("That file is larger than 1 MB.", "warning")
            return redirect(url_for("pages.pipeline"))
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            flash("The file must be saved as UTF-8 text.", "warning")
            return redirect(url_for("pages.pipeline"))
        source = CsvSource(text=text, name=os.path.basename(upload.filename))
    else:
        flash("Unknown pipeline source.", "warning")
        return redirect(url_for("pages.pipeline"))

    report = run_pipeline(
        source, get_db(), triggered_by=g.user["id"], dry_run=dry_run,
        output_dir=current_app.config.get("PIPELINE_OUTPUT_DIR"),
    )
    if report.status == "done":
        verb = "would be added" if dry_run else "added"
        flash(
            f"Pipeline run #{report.run_id} finished: {report.records_out} passage(s) {verb}, "
            f"{len(report.rejected)} row(s) rejected.",
            "success",
        )
    else:
        failed = next(stage for stage in report.stages if stage.status == "failed")
        flash(f"Pipeline run #{report.run_id} failed at {failed.name}: {failed.message}", "danger")
    return redirect(url_for("pages.pipeline", run=report.run_id))


@bp.route("/pipeline/sample.csv")
@login_required
def sample_csv():
    return send_file(
        os.path.join(BASE_DIR, "data", "raw", "passages.csv"),
        mimetype="text/csv",
        as_attachment=True,
        download_name="typetrack-passages-sample.csv",
    )


def architecture_context(standalone=False):
    return {
        "standalone": standalone,
        "mermaid": MERMAID,
        "descriptions": STAGE_DESCRIPTIONS,
        "live_url": current_app.config.get("PUBLIC_URL") or "",
        "repo_url": current_app.config.get("REPO_URL") or "",
    }


@bp.route("/architecture")
def architecture():
    return render_template("architecture.html", **architecture_context())


def load_slop_results():
    path = os.path.join(BASE_DIR, "docs", "slop-comparison.json")
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


@bp.route("/compare")
def compare():
    return render_template("compare.html", slop=load_slop_results())
