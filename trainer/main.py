import random
import secrets
import time

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from . import queries
from .auth import login_required
from .typing_logic import build_diff, collapse_whitespace, evaluate, mistyped_words, speed_verdict

bp = Blueprint("main", __name__)

LEVEL_HINTS = {
    "beginner": "Short words and simple sentences",
    "intermediate": "Everyday paragraphs with punctuation",
    "advanced": "Numbers, symbols and long words",
}


@bp.route("/")
def index():
    if g.user is not None:
        return redirect(url_for("main.dashboard"))
    return render_template("index.html")


@bp.route("/dashboard")
@login_required
def dashboard():
    if g.user["role"] == "instructor":
        return redirect(url_for("instructor.overview"))

    user_id = g.user["id"]
    board = queries.leaderboard(
        g.user["class_code"],
        current_app.config["LEADERBOARD_MIN_ACCURACY"],
        min_chars=current_app.config["LEADERBOARD_MIN_CHARS"],
    )
    rank = next((index + 1 for index, row in enumerate(board) if row["id"] == user_id), None)
    return render_template(
        "dashboard.html",
        summary=queries.user_summary(user_id),
        recent=queries.user_results(user_id, limit=5),
        top_errors=queries.user_top_errors(user_id, limit=6),
        rank=rank,
        class_size=len(board),
    )


@bp.route("/practice")
@login_required
def practice():
    levels = current_app.config["LEVELS"]
    selected = request.args.get("level")
    if selected not in levels:
        selected = None
    texts = queries.texts_by_level(selected)
    grouped = {
        level: [text for text in texts if text["level"] == level]
        for level in levels
        if selected in (None, level)
    }
    has_quotes = any(text["source"] == "zenquotes" for text in texts)
    return render_template("practice.html", grouped=grouped, selected=selected, has_quotes=has_quotes)


@bp.route("/practice/<int:text_id>")
@login_required
def practice_text(text_id):
    text = queries.get_text(text_id)
    if text is None:
        abort(404)
    attempt = _start_attempt("practice", text["level"], [text_id], None)
    return render_template(
        "typing.html",
        attempt=attempt,
        target=_build_target(attempt["text_ids"]),
        heading=text["title"],
        text=text,
    )


@bp.route("/test")
@login_required
def test_setup():
    return render_template(
        "test_setup.html",
        durations=current_app.config["TEST_DURATIONS"],
        counts=queries.text_counts_by_level(),
        level_hints=LEVEL_HINTS,
    )


@bp.route("/test/start")
@login_required
def test_start():
    level = request.args.get("level", "")
    duration = request.args.get("duration", type=int)
    if level not in current_app.config["LEVELS"] or duration not in current_app.config["TEST_DURATIONS"]:
        flash("Choose a level and a test length to begin.", "warning")
        return redirect(url_for("main.test_setup"))

    texts = queries.texts_by_level(level)
    if not texts:
        flash("There are no practice texts for that level yet.", "warning")
        return redirect(url_for("main.test_setup"))

    text_ids = _pick_texts_for_duration(texts, duration)
    attempt = _start_attempt("test", level, text_ids, duration)
    return render_template(
        "typing.html",
        attempt=attempt,
        target=_build_target(text_ids),
        heading=f"{level.title()} test, {duration} seconds",
    )


@bp.route("/submit", methods=["POST"])
@login_required
def submit():
    attempt = session.pop("attempt", None)
    if attempt is None or request.form.get("token") != attempt.get("token"):
        flash("That typing session has expired. Please start a new one.", "warning")
        return redirect(url_for("main.dashboard"))

    typed = request.form.get("typed", "")
    if not typed.strip():
        flash("Nothing was typed, so no result was saved.", "info")
        return redirect(_retry_url(attempt["mode"], attempt["level"], attempt["text_ids"], attempt["duration"]))

    elapsed = _trusted_elapsed(attempt, request.form.get("elapsed", type=float) or 0.0)
    target = _build_target(attempt["text_ids"])
    result = evaluate(target, typed, elapsed)

    if result.raw_wpm > current_app.config["MAX_PLAUSIBLE_WPM"]:
        flash("That result looks unrealistic and was not saved. Please try again.", "danger")
        return redirect(_retry_url(attempt["mode"], attempt["level"], attempt["text_ids"], attempt["duration"]))

    result_id = queries.save_result(g.user["id"], attempt, result, target, typed[: len(target)])
    return redirect(url_for("main.result", result_id=result_id))


@bp.route("/results/<int:result_id>")
@login_required
def result(result_id):
    row = queries.get_result(result_id)
    if row is None:
        abort(404)

    is_owner = row["user_id"] == g.user["id"]
    is_class_instructor = (
        g.user["role"] == "instructor" and row["class_code"] == g.user["class_code"]
    )
    if not (is_owner or is_class_instructor):
        abort(403)

    diff = []
    lookup_words = []
    if row["target_text"] and row["typed_text"]:
        diff = build_diff(row["target_text"], row["typed_text"])
        lookup_words = mistyped_words(row["target_text"], row["typed_text"])

    if is_owner:
        back_url = url_for("stats.history")
    else:
        back_url = url_for("instructor.student_detail", user_id=row["user_id"])

    return render_template(
        "result.html",
        result=row,
        is_owner=is_owner,
        errors=queries.result_errors(result_id),
        diff=diff,
        lookup_words=lookup_words,
        verdict=speed_verdict(row["wpm"], row["accuracy"]),
        retry_url=_retry_url(row["mode"], row["level"], [row["text_id"]], row["duration_seconds"]),
        back_url=back_url,
    )


def _start_attempt(mode, level, text_ids, duration):
    attempt = {
        "token": secrets.token_urlsafe(12),
        "mode": mode,
        "level": level,
        "text_ids": text_ids,
        "duration": duration,
        "started_at": time.time(),
    }
    session["attempt"] = attempt
    return attempt


def _build_target(text_ids):
    return " ".join(collapse_whitespace(content) for content in queries.text_contents(text_ids))


def _pick_texts_for_duration(texts, duration):
    needed = duration * current_app.config["TEST_CHARS_PER_SECOND"]
    pool = list(texts)
    random.shuffle(pool)
    chosen, total, index = [], 0, 0
    while total < needed:
        text = pool[index % len(pool)]
        chosen.append(text["id"])
        total += len(text["content"]) + 1
        index += 1
    return chosen


def _trusted_elapsed(attempt, client_elapsed):
    server_elapsed = time.time() - attempt["started_at"]
    elapsed = min(max(client_elapsed, 1.0), server_elapsed + 1.0)
    if attempt["duration"]:
        elapsed = min(elapsed, float(attempt["duration"]))
    return round(max(elapsed, 1.0), 2)


def _retry_url(mode, level, text_ids, duration):
    if mode == "test" and duration:
        return url_for("main.test_start", level=level, duration=duration)
    if text_ids and text_ids[0] and queries.get_text(text_ids[0]) is not None:
        return url_for("main.practice_text", text_id=text_ids[0])
    # The text was deleted (or this was a test result): fall back to the level's list.
    return url_for("main.practice", level=level)
