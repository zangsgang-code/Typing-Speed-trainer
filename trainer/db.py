import random
import sqlite3
from collections import Counter
from datetime import datetime, timedelta, timezone

import click
from flask import current_app, g
from werkzeug.security import generate_password_hash

from .seed_data import DEMO_USERS, NEIGHBOR_KEYS, PRACTICE_TEXTS
from .typing_logic import accuracy_percent, words_per_minute


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(with_demo=True):
    db = get_db()
    with current_app.open_resource("schema.sql") as schema:
        db.executescript(schema.read().decode("utf-8"))
    apply_race_schema(db)
    instructor_id = _seed_users(db) if with_demo else None
    _seed_texts(db, instructor_id)
    if with_demo:
        _seed_demo_results(db, random.Random(42))
    db.commit()


def ensure_database():
    db = get_db()
    exists = db.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'users'"
    ).fetchone()
    if exists is None:
        init_db(with_demo=current_app.config.get("SEED_DEMO", True))
    else:
        apply_race_schema(db)
        db.commit()
    close_db()


def apply_race_schema(db):
    with current_app.open_resource("race_schema.sql") as schema:
        db.executescript(schema.read().decode("utf-8"))


def _seed_users(db):
    instructor_id = None
    for user in DEMO_USERS:
        cursor = db.execute(
            "INSERT INTO users (username, full_name, password_hash, role, class_code) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                user["username"],
                user["full_name"],
                generate_password_hash(user["password"]),
                user["role"],
                user["class_code"],
            ),
        )
        if user["role"] == "instructor" and instructor_id is None:
            instructor_id = cursor.lastrowid
    return instructor_id


def _seed_texts(db, instructor_id):
    db.executemany(
        "INSERT INTO texts (title, level, content, created_by) VALUES (?, ?, ?, ?)",
        [(t["title"], t["level"], t["content"], instructor_id) for t in PRACTICE_TEXTS],
    )


def _seed_demo_results(db, rng):
    students = db.execute("SELECT id FROM users WHERE role = 'student' ORDER BY id").fetchall()
    texts = db.execute("SELECT id, level FROM texts").fetchall()
    now = datetime.now(timezone.utc)
    alphabet = "abcdefghijklmnopqrstuvwxyz"

    for position, student in enumerate(students):
        weak_keys = rng.sample(list("etaoinsrlcdhumpgy,.;"), 4) + [" "]
        base_speed = 26 + position * 7
        for attempt in range(12):
            text = rng.choice(texts)
            mode = "practice" if attempt % 3 == 2 else "test"
            duration = rng.choice([30, 60, 120]) if mode == "test" else None
            elapsed = float(duration) if duration else round(rng.uniform(35, 90), 1)
            target_wpm = base_speed + attempt * 1.3 + rng.uniform(-3, 3)
            target_accuracy = min(99.0, 84 + attempt * 0.9 + rng.uniform(-3, 3))
            correct = max(1, round(target_wpm * 5 * elapsed / 60))
            typed = max(correct, round(correct * 100 / target_accuracy))
            created_at = now - timedelta(days=(12 - attempt) * 2, hours=rng.randint(0, 8))

            cursor = db.execute(
                "INSERT INTO results (user_id, text_id, mode, level, duration_seconds, "
                "elapsed_seconds, typed_chars, correct_chars, error_count, wpm, raw_wpm, "
                "accuracy, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    student["id"],
                    text["id"],
                    mode,
                    text["level"],
                    duration,
                    elapsed,
                    typed,
                    correct,
                    typed - correct,
                    words_per_minute(correct, elapsed),
                    words_per_minute(typed, elapsed),
                    accuracy_percent(correct, typed),
                    created_at.strftime("%Y-%m-%d %H:%M:%S"),
                ),
            )

            mistakes = Counter()
            for expected in rng.choices(weak_keys, weights=[5, 4, 3, 2, 2], k=typed - correct):
                actual = rng.choice(NEIGHBOR_KEYS.get(expected, alphabet))
                mistakes[(expected, actual)] += 1
            db.executemany(
                "INSERT INTO char_errors (result_id, expected_char, typed_char, count) "
                "VALUES (?, ?, ?, ?)",
                [(cursor.lastrowid, e, a, c) for (e, a), c in mistakes.items()],
            )


@click.command("init-db")
@click.option("--no-demo", is_flag=True, help="Create an empty database with practice texts only.")
def init_db_command(no_demo):
    init_db(with_demo=not no_demo)
    click.echo("Database initialized.")


def init_app(app):
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
