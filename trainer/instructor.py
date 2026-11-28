from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, url_for

from . import queries
from .auth import instructor_required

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
    return render_template(
        "instructor/overview.html",
        students=students,
        summary=_class_summary(students),
        top_errors=queries.class_top_errors(g.user["class_code"], limit=8),
    )


@bp.route("/students/<int:user_id>")
@instructor_required
def student_detail(user_id):
    student = _student_in_class_or_404(user_id)
    return render_template(
        "instructor/student.html",
        student=student,
        summary=queries.user_summary(user_id),
        results=queries.user_results(user_id),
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
    text = queries.get_text(text_id)
    if text is None:
        abort(404)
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
    text = queries.get_text(text_id)
    if text is None:
        abort(404)
    queries.delete_text(text_id)
    flash(f"Deleted \"{text['title']}\".", "info")
    return redirect(url_for("instructor.texts"))
