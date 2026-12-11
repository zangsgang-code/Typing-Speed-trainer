"""TypeTrack's own RESTful API. Every response is JSON; every error is {"error": "..."}."""

import functools

from flask import Blueprint, current_app, g, jsonify, request, session
from werkzeug.security import check_password_hash

from services import ServiceError, get_dictionary_service, get_quotes_service

from . import queries
from . import race_engine as engine
from .validation import clean_text_fields, text_error

bp = Blueprint("api", __name__, url_prefix="/api")

PERIODS = {"all": None, "30": 30, "7": 7}


def error(message, status):
    return jsonify({"error": message}), status


def api_login_required(view):
    @functools.wraps(view)
    def wrapped(**kwargs):
        if g.user is None:
            return error("Log in first.", 401)
        return view(**kwargs)

    return wrapped


def api_instructor_required(view):
    @functools.wraps(view)
    def wrapped(**kwargs):
        if g.user is None:
            return error("Log in first.", 401)
        if g.user["role"] != "instructor":
            return error("Only instructors can do this.", 403)
        return view(**kwargs)

    return wrapped


@bp.before_request
def require_json_body():
    if request.method in ("POST", "PUT", "PATCH") and not request.is_json:
        return error("Send a JSON body with the header Content-Type: application/json.", 415)
    return None


def _json():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else None


def _int_arg(name, default, minimum, maximum):
    try:
        value = int(request.args.get(name, default))
    except (TypeError, ValueError):
        return default
    return max(minimum, min(value, maximum))


def user_json(user):
    return {
        "id": user["id"],
        "username": user["username"],
        "full_name": user["full_name"],
        "role": user["role"],
        "class_code": user["class_code"],
    }


def text_json(text):
    can_edit = bool(
        g.user is not None
        and g.user["role"] == "instructor"
        and (text["created_by"] is None or text["created_by"] == g.user["id"])
    )
    return {
        "id": text["id"],
        "title": text["title"],
        "level": text["level"],
        "content": text["content"],
        "words": len(text["content"].split()),
        "source": text["source"],
        "attribution": text["attribution"],
        "difficulty": text["difficulty"],
        "created_by": text["created_by"],
        "author": text["author"] if "author" in text.keys() else None,
        "created_at": text["created_at"],
        "can_edit": can_edit,
    }


def result_json(row, errors=None):
    data = {
        key: row[key]
        for key in (
            "id", "user_id", "text_id", "mode", "level", "duration_seconds", "elapsed_seconds",
            "typed_chars", "correct_chars", "error_count", "wpm", "raw_wpm", "accuracy", "created_at",
        )
    }
    if errors is not None:
        data["char_errors"] = [
            {"expected": e["expected_char"], "typed": e["typed_char"], "count": e["count"]} for e in errors
        ]
    return data


def _target_student_id():
    student_id = request.args.get("student_id", type=int)
    if student_id is None or student_id == g.user["id"]:
        return g.user["id"], None
    if g.user["role"] != "instructor":
        return None, error("Students can only see their own data.", 403)
    student = queries.get_user(student_id)
    if student is None or student["role"] != "student" or student["class_code"] != g.user["class_code"]:
        return None, error("No student with that id in your class.", 404)
    return student_id, None


@bp.route("/session", methods=["POST"])
def create_session():
    from .auth import _clear_failures, _recent_failures, _record_failure, _start_session, _throttle_key

    data = _json()
    if data is None:
        return error("Send a JSON object with username and password.", 400)
    username = str(data.get("username") or "").strip().lower()
    password = str(data.get("password") or "")
    if not username or not password:
        return error("Username and password are required.", 400)
    key = _throttle_key(username)
    if _recent_failures(key) >= current_app.config["LOGIN_MAX_ATTEMPTS"]:
        return error("Too many failed attempts. Please wait a few minutes and try again.", 429)
    user = queries.get_user_by_username(username)
    if user is None or not check_password_hash(user["password_hash"], password):
        _record_failure(key)
        return error("Incorrect username or password.", 401)
    _clear_failures(key)
    _start_session(user["id"])
    return jsonify({"user": user_json(user)}), 200


@bp.route("/session", methods=["DELETE"])
def delete_session():
    session.clear()
    return "", 204


@bp.route("/me")
@api_login_required
def me():
    return jsonify({"user": user_json(g.user)})


@bp.route("/texts")
@api_login_required
def list_texts():
    level = request.args.get("level") or None
    if level is not None and level not in current_app.config["LEVELS"]:
        return error("level must be beginner, intermediate or advanced.", 400)
    texts = [text_json(row) for row in queries.texts_with_authors() if level in (None, row["level"])]
    return jsonify({"texts": texts, "count": len(texts)})


@bp.route("/texts/<int:text_id>")
@api_login_required
def get_text(text_id):
    text = queries.text_with_author(text_id)
    if text is None:
        return error("Practice text not found.", 404)
    return jsonify(text_json(text))


@bp.route("/texts", methods=["POST"])
@api_instructor_required
def create_text():
    data = _json()
    if data is None:
        return error("Send a JSON object with title, level and content.", 400)
    fields = clean_text_fields(data)
    problem = text_error(fields, current_app.config["LEVELS"])
    if problem:
        return error(problem, 400)
    if queries.title_taken(fields["title"]):
        return error(f'A practice text called "{fields["title"]}" already exists.', 409)
    from models import Passage

    text_id = queries.create_text_returning_id(
        fields["title"], fields["level"], fields["content"], g.user["id"],
        Passage(fields["title"], fields["content"]).compute_difficulty(),
    )
    return jsonify(text_json(queries.text_with_author(text_id))), 201


def _editable_text(text_id):
    text = queries.text_with_author(text_id)
    if text is None:
        return None, error("Practice text not found.", 404)
    if text["created_by"] is not None and text["created_by"] != g.user["id"]:
        return None, error("You can only change your own practice texts or shared ones.", 403)
    return text, None


@bp.route("/texts/<int:text_id>", methods=["PUT"])
@api_instructor_required
def update_text(text_id):
    text, problem = _editable_text(text_id)
    if problem:
        return problem
    data = _json()
    if data is None:
        return error("Send a JSON object with title, level and content.", 400)
    merged = {key: data.get(key, text[key]) for key in ("title", "level", "content")}
    fields = clean_text_fields(merged)
    message = text_error(fields, current_app.config["LEVELS"])
    if message:
        return error(message, 400)
    if queries.title_taken(fields["title"], exclude_id=text_id):
        return error(f'A practice text called "{fields["title"]}" already exists.', 409)
    queries.update_text(text_id, fields["title"], fields["level"], fields["content"])
    return jsonify(text_json(queries.text_with_author(text_id)))


@bp.route("/texts/<int:text_id>", methods=["DELETE"])
@api_instructor_required
def delete_text(text_id):
    _, problem = _editable_text(text_id)
    if problem:
        return problem
    queries.delete_text(text_id)
    return "", 204


@bp.route("/results")
@api_login_required
def list_results():
    student_id, problem = _target_student_id()
    if problem:
        return problem
    mode = request.args.get("mode")
    if mode not in (None, "test", "practice"):
        return error("mode must be test or practice.", 400)
    limit = _int_arg("limit", 20, 1, 100)
    offset = _int_arg("offset", 0, 0, 1_000_000)
    rows = queries.user_results(student_id, mode, limit=limit, offset=offset)
    return jsonify(
        {
            "results": [result_json(row) for row in rows],
            "total": queries.count_user_results(student_id, mode),
            "limit": limit,
            "offset": offset,
        }
    )


@bp.route("/results/<int:result_id>")
@api_login_required
def get_result(result_id):
    row = queries.get_result(result_id)
    if row is None:
        return error("Result not found.", 404)
    is_owner = row["user_id"] == g.user["id"]
    is_class_instructor = g.user["role"] == "instructor" and row["class_code"] == g.user["class_code"]
    if not (is_owner or is_class_instructor):
        return error("You cannot see this result.", 403)
    return jsonify(result_json(row, queries.result_errors(result_id)))


@bp.route("/stats/summary")
@api_login_required
def stats_summary():
    student_id, problem = _target_student_id()
    if problem:
        return problem
    return jsonify({"user_id": student_id, **queries.user_summary(student_id)})


@bp.route("/stats/errors")
@api_login_required
def stats_errors():
    student_id, problem = _target_student_id()
    if problem:
        return problem
    limit = _int_arg("limit", 10, 1, 50)
    return jsonify({"user_id": student_id, "errors": queries.user_top_errors(student_id, limit=limit)})


@bp.route("/leaderboard")
@api_login_required
def leaderboard():
    level = request.args.get("level") or None
    if level is not None and level not in current_app.config["LEVELS"]:
        return error("level must be beginner, intermediate or advanced.", 400)
    period = request.args.get("period", "all")
    if period not in PERIODS:
        return error("period must be all, 30 or 7.", 400)
    rows = queries.leaderboard(
        g.user["class_code"],
        current_app.config["LEADERBOARD_MIN_ACCURACY"],
        level=level,
        days=PERIODS[period],
        min_chars=current_app.config["LEADERBOARD_MIN_CHARS"],
    )
    return jsonify(
        {
            "class_code": g.user["class_code"],
            "leaderboard": [
                {
                    "rank": index,
                    "user_id": row["id"],
                    "full_name": row["full_name"],
                    "username": row["username"],
                    "best_wpm": row["best_wpm"],
                    "avg_accuracy": row["avg_accuracy"],
                    "tests": row["tests"],
                    "last_test": row["last_test"],
                }
                for index, row in enumerate(rows, start=1)
            ],
        }
    )


def _race_for_player(code):
    race = engine.get_race(code)
    if race is None:
        return None, error("No race uses that code.", 404)
    if engine.player_for(race["id"], g.user["id"]) is None:
        return None, error("You are not in this race.", 403)
    return race, None


@bp.route("/races", methods=["POST"])
@api_login_required
def create_race():
    data = _json()
    if data is None:
        return error("Send a JSON object with kind, level and (for AI races) difficulty.", 400)
    kind = data.get("kind")
    level = data.get("level")
    difficulty = data.get("difficulty")
    if kind not in ("room", "ai"):
        return error("kind must be room or ai.", 400)
    if level not in current_app.config["LEVELS"]:
        return error("level must be beginner, intermediate or advanced.", 400)
    if kind == "ai" and difficulty not in current_app.config["AI_DIFFICULTIES"]:
        return error("difficulty must be easy, normal or hard.", 400)
    try:
        code = engine.create_race(g.user["id"], kind, level, difficulty)
    except engine.RaceError as problem:
        return error(str(problem), 409)
    return jsonify(engine.build_state(engine.get_race(code), g.user["id"])), 201


@bp.route("/races/<code>")
@api_login_required
def race_state(code):
    race, problem = _race_for_player(code)
    if problem:
        return problem
    return jsonify(engine.build_state(race, g.user["id"]))


@bp.route("/races/<code>/players", methods=["POST"])
@api_login_required
def join_race(code):
    race = engine.get_race(code)
    if race is None:
        return error("No race uses that code.", 404)
    already = engine.player_for(race["id"], g.user["id"]) is not None
    try:
        engine.join_race(race["code"], g.user["id"])
    except engine.RaceError as problem:
        return error(str(problem), 409)
    return jsonify(engine.build_state(engine.get_race(race["code"]), g.user["id"])), 200 if already else 201


@bp.route("/races/<code>/players/me", methods=["PUT"])
@api_login_required
def update_progress(code):
    race, problem = _race_for_player(code)
    if problem:
        return problem
    data = _json()
    if data is None or not isinstance(data.get("typed", ""), str):
        return error("Send a JSON object with typed (text) and mistakes (number).", 400)
    try:
        mistakes = int(data.get("mistakes", 0))
    except (TypeError, ValueError):
        return error("mistakes must be a whole number.", 400)
    try:
        race = engine.record_progress(race, g.user["id"], data.get("typed", "")[:5000], mistakes)
    except engine.RaceError as problem:
        payload = {"error": str(problem), "state": engine.build_state(race, g.user["id"])}
        return jsonify(payload), 400
    return jsonify(engine.build_state(race, g.user["id"]))


@bp.route("/races/<code>/players/me", methods=["DELETE"])
@api_login_required
def leave_race(code):
    race, problem = _race_for_player(code)
    if problem:
        return problem
    if race["status"] != "waiting":
        return error("You can only leave a race before it starts.", 409)
    engine.leave_race(race, g.user["id"])
    return "", 204


@bp.route("/races/<code>/start", methods=["POST"])
@api_login_required
def start_race(code):
    race, problem = _race_for_player(code)
    if problem:
        return problem
    if race["host_id"] != g.user["id"]:
        return error("Only the host can start the race.", 403)
    try:
        race = engine.start_race(race, g.user["id"])
    except engine.RaceError as problem:
        return error(str(problem), 409)
    return jsonify(engine.build_state(race, g.user["id"]))


def run_json(run, stages, rejects):
    return {
        "id": run["id"],
        "source": run["source"],
        "status": run["status"],
        "records_in": run["records_in"],
        "records_out": run["records_out"],
        "rejected": run["rejected"],
        "started_at": run["started_at"],
        "duration_ms": run["duration_ms"],
        "dry_run": bool(run["dry_run"]),
        "triggered_by": run["triggered_name"],
        "stages": [
            {key: stage[key] for key in ("position", "name", "status", "records_in", "records_out", "rejected", "duration_ms", "message")}
            for stage in stages
        ],
        "rejects": [{key: row[key] for key in ("stage", "row_number", "title", "reason")} for row in rejects],
    }


@bp.route("/pipeline/runs")
@api_login_required
def list_pipeline_runs():
    limit = _int_arg("limit", 20, 1, 100)
    runs = [
        {key: run[key] for key in ("id", "source", "status", "records_in", "records_out", "rejected", "started_at", "duration_ms")}
        for run in queries.pipeline_runs(limit)
    ]
    return jsonify({"runs": runs})


@bp.route("/pipeline/runs/latest")
@api_login_required
def latest_pipeline_run():
    run_id = queries.latest_pipeline_run_id()
    if run_id is None:
        return error("The pipeline has not run yet.", 404)
    return jsonify(run_json(*queries.pipeline_run(run_id)))


@bp.route("/pipeline/runs/<int:run_id>")
@api_login_required
def get_pipeline_run(run_id):
    run, stages, rejects = queries.pipeline_run(run_id)
    if run is None:
        return error("Pipeline run not found.", 404)
    return jsonify(run_json(run, stages, rejects))


@bp.route("/pipeline/runs", methods=["POST"])
@api_instructor_required
def create_pipeline_run():
    from pipeline.run import make_source, run_pipeline
    from pipeline.sources import JsonSource

    from .db import get_db

    data = _json()
    if data is None:
        return error("Send a JSON object with source (sample, quotes or rows).", 400)
    kind = data.get("source")
    dry_run = bool(data.get("dry_run", False))
    if kind == "sample":
        source = make_source("csv")
    elif kind == "quotes":
        source = make_source("quotes", quotes_service=get_quotes_service(), limit=_safe_limit(data.get("limit")))
    elif kind == "rows":
        rows = data.get("rows")
        if not isinstance(rows, list) or not rows:
            return error("rows must be a non-empty list of passages.", 400)
        if len(rows) > 200:
            return error("Send at most 200 rows at a time.", 400)
        source = JsonSource(rows=rows, name="API request")
    else:
        return error("source must be sample, quotes or rows.", 400)
    report = run_pipeline(
        source, get_db(), triggered_by=g.user["id"], dry_run=dry_run,
        output_dir=current_app.config.get("PIPELINE_OUTPUT_DIR"),
    )
    return jsonify(run_json(*queries.pipeline_run(report.run_id))), 201


def _safe_limit(value):
    try:
        return max(1, min(int(value), 50))
    except (TypeError, ValueError):
        return 20


@bp.route("/dictionary/<word>")
@api_login_required
def dictionary(word):
    try:
        entry = get_dictionary_service().lookup(word)
    except ServiceError as problem:
        return error(str(problem), problem.status_code)
    return jsonify({**entry, "source": "Free Dictionary API (dictionaryapi.dev)"})


@bp.route("/quotes")
@api_login_required
def quotes():
    limit = _int_arg("limit", 5, 1, 50)
    try:
        items = get_quotes_service().fetch_quotes(limit)
    except ServiceError as problem:
        return error(str(problem), problem.status_code)
    return jsonify({"quotes": items, "attribution": "Inspirational quotes provided by ZenQuotes API (https://zenquotes.io/)"})
