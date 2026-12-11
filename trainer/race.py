from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)

from . import race_engine as engine
from .auth import login_required

bp = Blueprint("race", __name__, url_prefix="/race")


def _race_or_404(code):
    race = engine.get_race(code)
    if race is None:
        abort(404)
    return race


def _player_race_or_403(code):
    race = _race_or_404(code)
    if engine.player_for(race["id"], g.user["id"]) is None:
        abort(403)
    return race


def _create(kind, level, difficulty=None):
    try:
        code = engine.create_race(g.user["id"], kind, level, difficulty)
    except engine.RaceError as error:
        flash(str(error), "warning")
        return redirect(url_for("race.lobby"))
    return redirect(url_for("race.room", code=code))


@bp.route("/")
@login_required
def lobby():
    return render_template(
        "race/lobby.html",
        profiles=engine.AI_PROFILES,
        recent=engine.recent_races(g.user["id"]),
        code=engine.normalize_code(request.args.get("code", "")),
    )


@bp.route("/create", methods=["POST"])
@login_required
def create():
    level = request.form.get("level", "")
    if level not in current_app.config["LEVELS"]:
        flash("Choose a level for your room.", "warning")
        return redirect(url_for("race.lobby"))
    return _create("room", level)


@bp.route("/ai", methods=["POST"])
@login_required
def ai():
    level = request.form.get("level", "")
    difficulty = request.form.get("difficulty", "")
    if level not in current_app.config["LEVELS"] or difficulty not in current_app.config["AI_DIFFICULTIES"]:
        flash("Choose a level and an AI difficulty.", "warning")
        return redirect(url_for("race.lobby"))
    return _create("ai", level, difficulty)


@bp.route("/join", methods=["POST"])
@login_required
def join():
    code = engine.normalize_code(request.form.get("code", ""))
    if len(code) != engine.CODE_LENGTH:
        flash(f"Enter the {engine.CODE_LENGTH}-character room code.", "warning")
        return redirect(url_for("race.lobby", code=code))
    try:
        code = engine.join_race(code, g.user["id"])
    except engine.RaceError as error:
        flash(str(error), "warning")
        return redirect(url_for("race.lobby", code=code))
    return redirect(url_for("race.room", code=code))


@bp.route("/<code>")
@login_required
def room(code):
    race = _race_or_404(code)
    if race["code"] != code:
        return redirect(url_for("race.room", code=race["code"]))
    race = engine.refresh(race)
    if engine.player_for(race["id"], g.user["id"]) is None:
        return render_template(
            "race/join.html",
            race=race,
            problem=engine.join_problem(race),
            player_count=len(engine.players(race["id"])),
        )
    return render_template(
        "race/room.html",
        race=race,
        profile=engine.AI_PROFILES.get(race["difficulty"] or ""),
    )


@bp.route("/<code>/state")
@login_required
def state(code):
    race = _player_race_or_403(code)
    return jsonify(engine.build_state(race, g.user["id"]))


@bp.route("/<code>/start", methods=["POST"])
@login_required
def start(code):
    race = _player_race_or_403(code)
    try:
        race = engine.start_race(race, g.user["id"])
    except engine.RaceError as error:
        payload = engine.build_state(race, g.user["id"])
        payload["error"] = str(error)
        return jsonify(payload), 400
    return jsonify(engine.build_state(race, g.user["id"]))


@bp.route("/<code>/progress", methods=["POST"])
@login_required
def progress(code):
    race = _player_race_or_403(code)
    data = request.get_json(silent=True) or {}
    typed = str(data.get("typed", ""))[:5000]
    try:
        mistakes = int(data.get("mistakes", 0))
    except (TypeError, ValueError):
        mistakes = 0
    error = None
    try:
        race = engine.record_progress(race, g.user["id"], typed, mistakes)
    except engine.RaceError as problem:
        error = str(problem)
    payload = engine.build_state(race, g.user["id"])
    if error:
        payload["error"] = error
    return jsonify(payload)


@bp.route("/<code>/leave", methods=["POST"])
@login_required
def leave(code):
    race = _player_race_or_403(code)
    engine.leave_race(race, g.user["id"])
    flash("You left the room.", "info")
    return redirect(url_for("race.lobby"))


@bp.route("/<code>/rematch", methods=["POST"])
@login_required
def rematch(code):
    race = _player_race_or_403(code)
    try:
        new_code = engine.rematch(race, g.user["id"])
    except engine.RaceError as error:
        flash(str(error), "warning")
        return redirect(url_for("race.room", code=race["code"]))
    return redirect(url_for("race.room", code=new_code))
