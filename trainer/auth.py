import functools
import hmac
import re
import threading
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
from werkzeug.security import check_password_hash, generate_password_hash

from . import queries
from .db import get_db

bp = Blueprint("auth", __name__, url_prefix="/auth")

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_]{3,30}$")
CLASS_CODE_PATTERN = re.compile(r"^[A-Z0-9-]{3,12}$")

_attempts_lock = threading.Lock()


@bp.before_app_request
def load_logged_in_user():
    user_id = session.get("user_id")
    g.user = queries.get_user(user_id) if user_id is not None else None


def login_required(view):
    @functools.wraps(view)
    def wrapped_view(**kwargs):
        if g.user is None:
            flash("Please log in to continue.", "info")
            return redirect(url_for("auth.login", next=request.path))
        return view(**kwargs)

    return wrapped_view


def instructor_required(view):
    @functools.wraps(view)
    def wrapped_view(**kwargs):
        if g.user is None:
            flash("Please log in to continue.", "info")
            return redirect(url_for("auth.login", next=request.path))
        if g.user["role"] != "instructor":
            abort(403)
        return view(**kwargs)

    return wrapped_view


def _start_session(user_id):
    session.clear()
    session.permanent = True
    session["user_id"] = user_id


# ---- login throttling ------------------------------------------------------


def _throttle_key(username):
    return (request.remote_addr or "", username)


def _recent_failures(key):
    """Failed login timestamps for this key that are still inside the lockout window."""
    attempts = current_app.extensions["login_attempts"]
    window = current_app.config["LOGIN_LOCKOUT_SECONDS"]
    now = time.time()
    with _attempts_lock:
        stamps = [stamp for stamp in attempts.get(key, []) if now - stamp < window]
        if stamps:
            attempts[key] = stamps
        else:
            attempts.pop(key, None)
        return len(stamps)


def _record_failure(key):
    attempts = current_app.extensions["login_attempts"]
    window = current_app.config["LOGIN_LOCKOUT_SECONDS"]
    now = time.time()
    with _attempts_lock:
        attempts.setdefault(key, []).append(now)
        if len(attempts) > 5000:
            for stale in [k for k, v in attempts.items() if now - v[-1] >= window]:
                del attempts[stale]


def _clear_failures(key):
    with _attempts_lock:
        current_app.extensions["login_attempts"].pop(key, None)


# ---- registration ----------------------------------------------------------


@bp.route("/register", methods=("GET", "POST"))
def register():
    if g.user is not None:
        return redirect(url_for("main.dashboard"))

    form = {"full_name": "", "username": "", "role": "student", "class_code": ""}
    if request.method == "POST":
        form = {key: request.form.get(key, "").strip() for key in form}
        form["class_code"] = form["class_code"].upper()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm", "")
        invite_code = request.form.get("invite_code", "").strip()
        error = _validate_registration(form, password, confirm, invite_code)

        if error is None:
            db = get_db()
            cursor = db.execute(
                "INSERT INTO users (username, full_name, password_hash, role, class_code) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    form["username"].lower(),
                    form["full_name"],
                    generate_password_hash(password),
                    form["role"],
                    form["class_code"],
                ),
            )
            db.commit()
            _start_session(cursor.lastrowid)
            flash(f"Welcome to TypeTrack, {form['full_name']}!", "success")
            return redirect(url_for("main.dashboard"))

        flash(error, "danger")

    return render_template("auth/register.html", form=form)


def check_password_rules(password, confirm):
    minimum = current_app.config["MIN_PASSWORD_LENGTH"]
    if len(password) < minimum:
        return f"Passwords must be at least {minimum} characters long."
    if password != confirm:
        return "The two passwords do not match."
    return None


def _validate_registration(form, password, confirm, invite_code):
    if not form["full_name"]:
        return "Please enter your full name."
    if not USERNAME_PATTERN.match(form["username"]):
        return "Usernames must be 3 to 30 letters, numbers or underscores."
    password_error = check_password_rules(password, confirm)
    if password_error:
        return password_error
    if form["role"] not in ("student", "instructor"):
        return "Choose whether you are a student or an instructor."
    if not CLASS_CODE_PATTERN.match(form["class_code"]):
        return "Class codes use 3 to 12 letters, numbers or dashes, for example CS101."
    if form["role"] == "instructor":
        expected = current_app.config.get("INSTRUCTOR_INVITE_CODE")
        if not expected:
            return "Instructor sign-up is turned off. Ask the site administrator for an account."
        if not hmac.compare_digest(invite_code.encode(), expected.encode()):
            return "That instructor invite code is not correct."
    if form["role"] == "student" and not queries.class_exists(form["class_code"]):
        return (
            f"No instructor has created class {form['class_code']} yet. "
            "Check the code with your instructor."
        )
    if queries.get_user_by_username(form["username"].lower()) is not None:
        return f"The username {form['username']} is already taken."
    return None


# ---- login, logout, password ----------------------------------------------


def _safe_next_url(next_url):
    if (
        next_url.startswith("/")
        and not next_url.startswith("//")
        and "\\" not in next_url
    ):
        return next_url
    return url_for("main.dashboard")


@bp.route("/login", methods=("GET", "POST"))
def login():
    if g.user is not None:
        return redirect(url_for("main.dashboard"))

    username = ""
    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")
        key = _throttle_key(username)

        if _recent_failures(key) >= current_app.config["LOGIN_MAX_ATTEMPTS"]:
            flash("Too many failed attempts. Please wait a few minutes and try again.", "danger")
            return render_template("auth/login.html", username=username), 429

        user = queries.get_user_by_username(username)
        if user is None or not check_password_hash(user["password_hash"], password):
            _record_failure(key)
            flash("Incorrect username or password.", "danger")
        else:
            _clear_failures(key)
            _start_session(user["id"])
            return redirect(_safe_next_url(request.args.get("next", "")))

    return render_template("auth/login.html", username=username)


@bp.route("/logout", methods=("POST",))
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("main.index"))


@bp.route("/password", methods=("GET", "POST"))
@login_required
def change_password():
    if request.method == "POST":
        current = request.form.get("current", "")
        new = request.form.get("password", "")
        confirm = request.form.get("confirm", "")

        if not check_password_hash(g.user["password_hash"], current):
            flash("Your current password is not correct.", "danger")
        elif new == current:
            flash("Choose a new password that is different from the current one.", "danger")
        else:
            error = check_password_rules(new, confirm)
            if error:
                flash(error, "danger")
            else:
                queries.set_password(g.user["id"], generate_password_hash(new))
                flash("Your password has been changed.", "success")
                return redirect(url_for("main.dashboard"))

    return render_template("auth/password.html")
