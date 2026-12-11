import sqlite3

import click
from flask import current_app, g

from .seed_data import PRACTICE_TEXTS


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


def init_db():
    db = get_db()
    with current_app.open_resource("schema.sql") as schema:
        db.executescript(schema.read().decode("utf-8"))
    apply_race_schema(db)
    db.executemany(
        "INSERT INTO texts (title, level, content) VALUES (?, ?, ?)",
        [(t["title"], t["level"], t["content"]) for t in PRACTICE_TEXTS],
    )
    db.commit()


def ensure_database():
    db = get_db()
    exists = db.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'users'"
    ).fetchone()
    if exists is None:
        init_db()
    else:
        apply_race_schema(db)
        db.commit()
    close_db()


def apply_race_schema(db):
    with current_app.open_resource("race_schema.sql") as schema:
        db.executescript(schema.read().decode("utf-8"))


@click.command("init-db")
def init_db_command():
    init_db()
    click.echo("Database reset. It now holds only the practice texts and no accounts.")


def init_app(app):
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
