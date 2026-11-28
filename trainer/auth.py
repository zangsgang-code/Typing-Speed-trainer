import functools
import re

from flask import Blueprint, abort, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from . import queries
from .db import get_db

bp = Blueprint("auth", __name__, url_prefix="/auth")

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_]{3,30}$")
CLASS_CODE_PATTERN = re.compile(r"^[A-Z0-9-]{3,12}$")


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
        error = _validate_registration(form, password, confirm)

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
            session.clear()
            session["user_id"] = cursor.lastrowid
            flash(f"Welcome to TypeTrack, {form['full_name']}!", "success")
            return redirect(url_for("main.dashboard"))

        flash(error, "danger")

    return render_template("auth/register.html", form=form)


def _validate_registration(form, password, confirm):
    if not form["full_name"]:
        return "Please enter your full name."
    if not USERNAME_PATTERN.match(form["username"]):
        return "Usernames must be 3 to 30 letters, numbers or underscores."
    if len(password) < 6:
        return "Passwords must be at least 6 characters long."
    if password != confirm:
        return "The two passwords do not match."
    if form["role"] not in ("student", "instructor"):
        return "Choose whether you are a student or an instructor."
    if not CLASS_CODE_PATTERN.match(form["class_code"]):
        return "Class codes use 3 to 12 letters, numbers or dashes, for example CS101."
    if form["role"] == "student" and not queries.class_exists(form["class_code"]):
        return (
            f"No instructor has created class {form['class_code']} yet. "
            "Check the code with your instructor."
        )
    if queries.get_user_by_username(form["username"].lower()) is not None:
        return f"The username {form['username']} is already taken."
    return None


@bp.route("/login", methods=("GET", "POST"))
def login():
    if g.user is not None:
        return redirect(url_for("main.dashboard"))

    username = ""
    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")
        user = queries.get_user_by_username(username)

        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Incorrect username or password.", "danger")
        else:
            session.clear()
            session["user_id"] = user["id"]
            next_url = request.args.get("next", "")
            if not next_url.startswith("/") or next_url.startswith("//"):
                next_url = url_for("main.dashboard")
            return redirect(next_url)

    return render_template("auth/login.html", username=username)


@bp.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("main.index"))
