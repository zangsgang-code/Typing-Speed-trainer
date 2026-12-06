import csv
import io

from flask import (
    Blueprint,
    Response,
    abort,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    url_for,
)
from werkzeug.security import generate_password_hash

from . import queries
from .auth import check_password_rules, instructor_required
from .pagination import get_page

bp = Blueprint("instructor", __name__, url_prefix="/instructor")


def _class_summary(students):
    active = [s for s in students if s["sessions"]]
    tested = [s for s in students if s["best_wpm"] is not None]
    return {
        "students": len(students),
        "active": len(active),
        "tests": sum(s["tests"] or 0 for s in students),
        "avg_best": round(sum(s["best_wpm"] for s in tested) / len(tested), 1) if tested else 0,
        "avg_accuracy": round(sum(s["avg_accuracy"] for s in active) / len(active), 1) if active else 0,
    }


def _student_in_class_or_404(user_id):
    student = queries.get_user(user_id)
    if student is None or student["role"] != "student" or student["class_code"] != g.user["class_code"]:
        abort(404)
    return student


def _text_for_instructor_or_403(text_id):
    """Load a text the signed-in instructor may change.

    System texts (no author) can be managed by any instructor; texts written by
    another instructor cannot.
    """
    text = queries.get_text(text_id)
    if text is None:
        abort(404)
    if text["created_by"] is not None and text["created_by"] != g.user["id"]:
        abort(403)
    return text


def _csv_safe(value):
    """Stop spreadsheet apps from running a cell that starts like a formula."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def _read_text_form():
    form = {
        "title": request.form.get("title", "").strip(),
        "level": request.form.get("level", ""),
        "content": " ".join(request.form.get("content", "").split()),
    }
    if len(form["title"]) < 3 or len(form["title"]) > 80:
        return form, "Titles must be between 3 and 80 characters."
    if form["level"] not in current_app.config["LEVELS"]:
        return form, "Please choose a level."
    if len(form["content"]) < 20:
        return form, "The practice text must be at least 20 characters long."
    return form, None


@bp.route("/")
@instructor_required
def overview():
    students = queries.class_students(g.user["class_code"])
    page = get_page(len(students))
    return render_template(
        "instructor/overview.html",
        students=students[page.offset : page.offset + page.per_page],
        page=page,
        summary=_class_summary(students),
        top_errors=queries.class_top_errors(g.user["class_code"], limit=8),
    )


@bp.route("/students/<int:user_id>")
@instructor_required
def student_detail(user_id):
    student = _student_in_class_or_404(user_id)
    page = get_page(queries.count_user_results(user_id))
    return render_template(
        "instructor/student.html",
        student=student,
        summary=queries.user_summary(user_id),
        results=queries.user_results(user_id, limit=page.per_page, offset=page.offset),
        page=page,
        top_errors=queries.user_top_errors(user_id, limit=8),
    )


@bp.route("/texts")
@instructor_required
def texts():
    return render_template("instructor/texts.html", texts=queries.texts_with_authors())


@bp.route("/texts/new", methods=("GET", "POST"))
@instructor_required
def new_text():
    form = {"title": "", "level": "beginner", "content": ""}
    if request.method == "POST":
        form, error = _read_text_form()
        if error is None:
            queries.create_text(form["title"], form["level"], form["content"], g.user["id"])
            flash(f"Added \"{form['title']}\" to the practice library.", "success")
            return redirect(url_for("instructor.texts"))
        flash(error, "danger")
    return render_template("instructor/text_form.html", form=form, is_new=True)


@bp.route("/texts/<int:text_id>/edit", methods=("GET", "POST"))
@instructor_required
def edit_text(text_id):
    text = _text_for_instructor_or_403(text_id)
    form = {"title": text["title"], "level": text["level"], "content": text["content"]}
    if request.method == "POST":
        form, error = _read_text_form()
        if error is None:
            queries.update_text(text_id, form["title"], form["level"], form["content"])
            flash(f"Saved changes to \"{form['title']}\".", "success")
            return redirect(url_for("instructor.texts"))
        flash(error, "danger")
    return render_template("instructor/text_form.html", form=form, is_new=False, text=text)


@bp.route("/texts/<int:text_id>/delete", methods=("POST",))
@instructor_required
def delete_text(text_id):
    text = _text_for_instructor_or_403(text_id)
    queries.delete_text(text_id)
    flash(f"Deleted \"{text['title']}\".", "info")
    return redirect(url_for("instructor.texts"))


@bp.route("/students/<int:user_id>/password", methods=("POST",))
@instructor_required
def reset_password(user_id):
    student = _student_in_class_or_404(user_id)
    password = request.form.get("password", "")
    error = check_password_rules(password, password)
    if error:
        flash(error, "danger")
    else:
        queries.set_password(user_id, generate_password_hash(password))
        flash(
            f"{student['full_name']}'s password was reset. Share the new password with them privately.",
            "success",
        )
    return redirect(url_for("instructor.student_detail", user_id=user_id))


@bp.route("/students/<int:user_id>/remove", methods=("POST",))
@instructor_required
def remove_student(user_id):
    student = _student_in_class_or_404(user_id)
    queries.delete_user(user_id)
    flash(f"Removed {student['full_name']} and their results.", "info")
    return redirect(url_for("instructor.overview"))


@bp.route("/export.csv")
@instructor_required
def export_csv():
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "username", "full_name", "result_id", "created_at_utc", "mode", "level",
            "duration_seconds", "elapsed_seconds", "typed_chars", "correct_chars",
            "error_count", "wpm", "raw_wpm", "accuracy",
        ]
    )
    for row in queries.class_results(g.user["class_code"]):
        writer.writerow(
            [
                _csv_safe(row["username"]), _csv_safe(row["full_name"]), row["id"],
                row["created_at"], row["mode"], row["level"], row["duration_seconds"],
                row["elapsed_seconds"], row["typed_chars"], row["correct_chars"],
                row["error_count"], row["wpm"], row["raw_wpm"], row["accuracy"],
            ]
        )
    filename = f"typetrack-{g.user['class_code']}-results.csv"
    return Response(
        buffer.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
