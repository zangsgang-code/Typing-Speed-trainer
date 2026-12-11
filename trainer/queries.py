from collections import defaultdict

from .db import get_db
from .typing_logic import key_name

def _level_order(column="level"):
    return f"CASE {column} WHEN 'beginner' THEN 1 WHEN 'intermediate' THEN 2 ELSE 3 END"


def get_user(user_id):
    return get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def get_user_by_username(username):
    return get_db().execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()


def set_password(user_id, password_hash):
    db = get_db()
    db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, user_id))
    db.commit()


def delete_user(user_id):
    """Remove a user. Their results and character errors are removed with them."""
    db = get_db()
    db.execute("DELETE FROM users WHERE id = ?", (user_id,))
    db.commit()


def class_exists(class_code):
    row = get_db().execute(
        "SELECT 1 FROM users WHERE role = 'instructor' AND class_code = ?", (class_code,)
    ).fetchone()
    return row is not None


def texts_by_level(level=None):
    db = get_db()
    if level:
        return db.execute(
            "SELECT * FROM texts WHERE level = ? ORDER BY title", (level,)
        ).fetchall()
    return db.execute(f"SELECT * FROM texts ORDER BY {_level_order()}, title").fetchall()


def texts_with_authors():
    return get_db().execute(
        "SELECT t.*, u.full_name AS author FROM texts t "
        "LEFT JOIN users u ON u.id = t.created_by "
        f"ORDER BY {_level_order('t.level')}, t.title"
    ).fetchall()


def text_counts_by_level():
    rows = get_db().execute("SELECT level, COUNT(*) AS total FROM texts GROUP BY level").fetchall()
    return {row["level"]: row["total"] for row in rows}


def title_taken(title, exclude_id=None):
    row = get_db().execute(
        "SELECT id FROM texts WHERE lower(title) = lower(?) AND id IS NOT ?", (title, exclude_id)
    ).fetchone()
    return row is not None


def text_with_author(text_id):
    return get_db().execute(
        "SELECT t.*, u.full_name AS author FROM texts t LEFT JOIN users u ON u.id = t.created_by WHERE t.id = ?",
        (text_id,),
    ).fetchone()


def create_text_returning_id(title, level, content, user_id, difficulty=None):
    db = get_db()
    cursor = db.execute(
        "INSERT INTO texts (title, level, content, created_by, source, difficulty) VALUES (?, ?, ?, ?, 'instructor', ?)",
        (title, level, content, user_id, difficulty),
    )
    db.commit()
    return cursor.lastrowid


def pipeline_runs(limit=20):
    return get_db().execute(
        "SELECT r.*, u.full_name AS triggered_name FROM pipeline_runs r "
        "LEFT JOIN users u ON u.id = r.triggered_by ORDER BY r.id DESC LIMIT ?",
        (limit,),
    ).fetchall()


def pipeline_run(run_id):
    run = get_db().execute(
        "SELECT r.*, u.full_name AS triggered_name FROM pipeline_runs r "
        "LEFT JOIN users u ON u.id = r.triggered_by WHERE r.id = ?",
        (run_id,),
    ).fetchone()
    if run is None:
        return None, [], []
    stages = get_db().execute(
        "SELECT * FROM pipeline_stages WHERE run_id = ? ORDER BY position", (run_id,)
    ).fetchall()
    rejects = get_db().execute(
        "SELECT * FROM pipeline_rejects WHERE run_id = ? ORDER BY id", (run_id,)
    ).fetchall()
    return run, stages, rejects


def latest_pipeline_run_id():
    row = get_db().execute("SELECT id FROM pipeline_runs ORDER BY id DESC LIMIT 1").fetchone()
    return row["id"] if row else None


def get_text(text_id):
    return get_db().execute("SELECT * FROM texts WHERE id = ?", (text_id,)).fetchone()


def text_contents(text_ids):
    if not text_ids:
        return []
    unique_ids = list(dict.fromkeys(text_ids))
    placeholders = ",".join("?" for _ in unique_ids)
    rows = get_db().execute(
        f"SELECT id, content FROM texts WHERE id IN ({placeholders})", tuple(unique_ids)
    ).fetchall()
    lookup = {row["id"]: row["content"] for row in rows}
    return [lookup[text_id] for text_id in text_ids if text_id in lookup]


def create_text(title, level, content, user_id):
    from models import Passage

    db = get_db()
    db.execute(
        "INSERT INTO texts (title, level, content, created_by, source, difficulty) VALUES (?, ?, ?, ?, 'instructor', ?)",
        (title, level, content, user_id, Passage(title, content).compute_difficulty()),
    )
    db.commit()


def update_text(text_id, title, level, content):
    from models import Passage

    db = get_db()
    db.execute(
        "UPDATE texts SET title = ?, level = ?, content = ?, difficulty = ? WHERE id = ?",
        (title, level, content, Passage(title, content).compute_difficulty(), text_id),
    )
    db.commit()


def delete_text(text_id):
    db = get_db()
    db.execute("DELETE FROM texts WHERE id = ?", (text_id,))
    db.commit()


def save_result(user_id, attempt, result, target_text, typed_text):
    db = get_db()
    cursor = db.execute(
        "INSERT INTO results (user_id, text_id, mode, level, duration_seconds, elapsed_seconds, "
        "typed_chars, correct_chars, error_count, wpm, raw_wpm, accuracy, target_text, typed_text) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            user_id,
            attempt["text_ids"][0] if attempt["text_ids"] else None,
            attempt["mode"],
            attempt["level"],
            attempt["duration"],
            result.elapsed_seconds,
            result.typed_chars,
            result.correct_chars,
            result.error_count,
            result.wpm,
            result.raw_wpm,
            result.accuracy,
            target_text,
            typed_text,
        ),
    )
    result_id = cursor.lastrowid
    db.executemany(
        "INSERT INTO char_errors (result_id, expected_char, typed_char, count) VALUES (?, ?, ?, ?)",
        [(result_id, e, t, c) for (e, t), c in result.char_errors.items()],
    )
    db.commit()
    return result_id


def get_result(result_id):
    return get_db().execute(
        "SELECT r.*, u.full_name, u.username, u.class_code, t.title AS text_title "
        "FROM results r JOIN users u ON u.id = r.user_id "
        "LEFT JOIN texts t ON t.id = r.text_id WHERE r.id = ?",
        (result_id,),
    ).fetchone()


def result_errors(result_id):
    return get_db().execute(
        "SELECT expected_char, typed_char, count FROM char_errors "
        "WHERE result_id = ? ORDER BY count DESC, expected_char",
        (result_id,),
    ).fetchall()


def user_summary(user_id):
    row = get_db().execute(
        "SELECT COUNT(*) AS total_sessions, "
        "SUM(CASE WHEN mode = 'test' THEN 1 ELSE 0 END) AS tests_taken, "
        "SUM(CASE WHEN mode = 'practice' THEN 1 ELSE 0 END) AS practice_sessions, "
        "MAX(CASE WHEN mode = 'test' THEN wpm END) AS best_wpm, "
        "ROUND(AVG(wpm), 1) AS avg_wpm, "
        "ROUND(AVG(accuracy), 1) AS avg_accuracy, "
        "ROUND(SUM(elapsed_seconds) / 60.0, 1) AS minutes_typed "
        "FROM results WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    return {key: (row[key] or 0) for key in row.keys()}


def count_user_results(user_id, mode=None):
    sql = "SELECT COUNT(*) AS total FROM results WHERE user_id = ?"
    params = [user_id]
    if mode in ("practice", "test"):
        sql += " AND mode = ?"
        params.append(mode)
    return get_db().execute(sql, params).fetchone()["total"]


def user_results(user_id, mode=None, limit=None, offset=0):
    sql = "SELECT * FROM results WHERE user_id = ?"
    params = [user_id]
    if mode in ("practice", "test"):
        sql += " AND mode = ?"
        params.append(mode)
    sql += " ORDER BY created_at DESC, id DESC"
    if limit:
        sql += " LIMIT ? OFFSET ?"
        params.extend([limit, offset])
    return get_db().execute(sql, params).fetchall()


def class_results(class_code):
    return get_db().execute(
        "SELECT u.username, u.full_name, r.id, r.created_at, r.mode, r.level, "
        "r.duration_seconds, r.elapsed_seconds, r.typed_chars, r.correct_chars, "
        "r.error_count, r.wpm, r.raw_wpm, r.accuracy "
        "FROM results r JOIN users u ON u.id = r.user_id "
        "WHERE u.class_code = ? AND u.role = 'student' "
        "ORDER BY u.full_name, r.created_at, r.id",
        (class_code,),
    ).fetchall()


def progress_series(user_id, limit=30):
    rows = get_db().execute(
        "SELECT wpm, accuracy, created_at FROM results WHERE user_id = ? "
        "ORDER BY created_at DESC, id DESC LIMIT ?",
        (user_id, limit),
    ).fetchall()
    return list(reversed(rows))


def _error_rows(where, params, limit):
    rows = get_db().execute(
        "SELECT ce.expected_char, ce.typed_char, SUM(ce.count) AS total "
        "FROM char_errors ce JOIN results r ON r.id = ce.result_id "
        "JOIN users u ON u.id = r.user_id "
        f"WHERE {where} GROUP BY ce.expected_char, ce.typed_char",
        params,
    ).fetchall()
    totals = defaultdict(int)
    substitutes = {}
    for row in rows:
        expected = row["expected_char"]
        totals[expected] += row["total"]
        if expected not in substitutes or row["total"] > substitutes[expected][1]:
            substitutes[expected] = (row["typed_char"], row["total"])
    grand_total = sum(totals.values()) or 1
    ordered = sorted(totals.items(), key=lambda item: (-item[1], item[0]))[:limit]
    return [
        {
            "char": expected,
            "total": total,
            "share": round(total / grand_total * 100, 1),
            "typed_as": key_name(substitutes[expected][0]),
        }
        for expected, total in ordered
    ]


def user_top_errors(user_id, limit=8):
    return _error_rows("r.user_id = ?", (user_id,), limit)


def class_top_errors(class_code, limit=10):
    return _error_rows("u.class_code = ? AND u.role = 'student'", (class_code,), limit)


def leaderboard(class_code, min_accuracy, level=None, days=None, min_chars=0):
    sql = (
        "SELECT u.id, u.full_name, u.username, MAX(r.wpm) AS best_wpm, "
        "ROUND(AVG(r.accuracy), 1) AS avg_accuracy, COUNT(r.id) AS tests, "
        "MAX(r.created_at) AS last_test "
        "FROM users u JOIN results r ON r.user_id = u.id "
        "WHERE u.class_code = ? AND u.role = 'student' AND r.mode = 'test' "
        "AND r.accuracy >= ? AND r.typed_chars >= ?"
    )
    params = [class_code, min_accuracy, min_chars]
    if level:
        sql += " AND r.level = ?"
        params.append(level)
    if days:
        sql += " AND r.created_at >= datetime('now', ?)"
        params.append(f"-{int(days)} days")
    sql += " GROUP BY u.id ORDER BY best_wpm DESC, avg_accuracy DESC, u.full_name"
    return get_db().execute(sql, params).fetchall()


def class_students(class_code):
    return get_db().execute(
        "SELECT u.id, u.full_name, u.username, COUNT(r.id) AS sessions, "
        "SUM(CASE WHEN r.mode = 'test' THEN 1 ELSE 0 END) AS tests, "
        "MAX(CASE WHEN r.mode = 'test' THEN r.wpm END) AS best_wpm, "
        "ROUND(AVG(r.wpm), 1) AS avg_wpm, "
        "ROUND(AVG(r.accuracy), 1) AS avg_accuracy, "
        "MAX(r.created_at) AS last_active "
        "FROM users u LEFT JOIN results r ON r.user_id = u.id "
        "WHERE u.class_code = ? AND u.role = 'student' "
        "GROUP BY u.id ORDER BY u.full_name",
        (class_code,),
    ).fetchall()
