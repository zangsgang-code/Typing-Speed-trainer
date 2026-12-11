import sqlite3

import click
from flask import current_app, g

from models import Passage

from .seed_data import PRACTICE_TEXTS

TEXT_COLUMNS = (
    ("source", "TEXT NOT NULL DEFAULT 'built-in'"),
    ("attribution", "TEXT"),
    ("difficulty", "REAL"),
)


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
    migrate(db)
    rows = []
    for text in PRACTICE_TEXTS:
        passage = Passage(text["title"], text["content"], text["level"])
        rows.append((text["title"], text["level"], text["content"], passage.compute_difficulty()))
    db.executemany("INSERT INTO texts (title, level, content, difficulty) VALUES (?, ?, ?, ?)", rows)
    db.commit()


def ensure_database():
    db = get_db()
    exists = db.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'users'"
    ).fetchone()
    if exists is None:
        init_db()
    else:
        migrate(db)
        db.commit()
    if current_app.config.get("SEED_SAMPLE_DATA") and _count(db, "users") == 0:
        from scripts.seed import seed_database

        seed_database(db, output_dir=current_app.config.get("PIPELINE_OUTPUT_DIR"))
    close_db()


def _count(db, table):
    return db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def _run_script(db, name):
    with current_app.open_resource(name) as schema:
        db.executescript(schema.read().decode("utf-8"))


def apply_race_schema(db):
    _run_script(db, "race_schema.sql")


def migrate(db):
    """Bring an older database up to date without losing its data."""
    _run_script(db, "race_schema.sql")
    _run_script(db, "pipeline_schema.sql")
    columns = {row[1] for row in db.execute("PRAGMA table_info(texts)").fetchall()}
    for name, definition in TEXT_COLUMNS:
        if name not in columns:
            db.execute(f"ALTER TABLE texts ADD COLUMN {name} {definition}")


@click.command("init-db")
def init_db_command():
    init_db()
    click.echo("Database reset. It now holds only the built-in practice texts and no accounts.")
    click.echo("Run `python -m scripts.seed` to load the sample users, results and races.")


def init_app(app):
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
