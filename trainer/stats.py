from flask import Blueprint, Response, abort, current_app, g, render_template, request

from . import charts, queries
from .auth import instructor_required, login_required
from .pagination import get_page

bp = Blueprint("stats", __name__)

PERIODS = (("all", "All time"), ("30", "Last 30 days"), ("7", "Last 7 days"))


def _chart_size():
    return "small" if request.args.get("size") == "small" else "normal"


def _png(data):
    return Response(data, mimetype="image/png", headers={"Cache-Control": "no-store"})


def _can_view_user(user_id):
    if user_id == g.user["id"]:
        return True
    if g.user["role"] != "instructor":
        return False
    student = queries.get_user(user_id)
    return student is not None and student["class_code"] == g.user["class_code"]


@bp.route("/history")
@login_required
def history():
    mode = request.args.get("mode")
    if mode not in ("practice", "test"):
        mode = None
    user_id = g.user["id"]
    page = get_page(queries.count_user_results(user_id, mode))
    return render_template(
        "history.html",
        mode=mode,
        results=queries.user_results(user_id, mode, limit=page.per_page, offset=page.offset),
        page=page,
        summary=queries.user_summary(user_id),
    )


@bp.route("/leaderboard")
@login_required
def leaderboard():
    level = request.args.get("level") or None
    if level not in current_app.config["LEVELS"]:
        level = None
    period = request.args.get("period", "all")
    if period not in dict(PERIODS):
        period = "all"
    rows = queries.leaderboard(
        g.user["class_code"],
        current_app.config["LEADERBOARD_MIN_ACCURACY"],
        level=level,
        days=None if period == "all" else int(period),
        min_chars=current_app.config["LEADERBOARD_MIN_CHARS"],
    )
    return render_template(
        "leaderboard.html",
        rows=rows,
        periods=PERIODS,
        selected_level=level,
        selected_period=period,
    )


@bp.route("/charts/progress/<int:user_id>.png")
@login_required
def progress_png(user_id):
    if not _can_view_user(user_id):
        abort(403)
    return _png(charts.progress_chart(queries.progress_series(user_id), size=_chart_size()))


@bp.route("/charts/errors/<int:user_id>.png")
@login_required
def errors_png(user_id):
    if not _can_view_user(user_id):
        abort(403)
    return _png(charts.error_chart(queries.user_top_errors(user_id, limit=10), size=_chart_size()))


@bp.route("/charts/class-errors.png")
@instructor_required
def class_errors_png():
    rows = queries.class_top_errors(g.user["class_code"], limit=10)
    return _png(charts.error_chart(rows, title="Most missed characters across the class", size=_chart_size()))
