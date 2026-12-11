import random
from collections import Counter
from datetime import datetime, timedelta, timezone

from werkzeug.security import generate_password_hash

from trainer.typing_logic import accuracy_percent, words_per_minute

SAMPLE_USERS = [
    {
        "username": "teacher",
        "full_name": "Ms. Rivera",
        "password": "teacher123",
        "role": "instructor",
        "class_code": "CS101",
    },
    {
        "username": "alice",
        "full_name": "Alice Tan",
        "password": "student123",
        "role": "student",
        "class_code": "CS101",
    },
    {
        "username": "ben",
        "full_name": "Ben Cruz",
        "password": "student123",
        "role": "student",
        "class_code": "CS101",
    },
    {
        "username": "carla",
        "full_name": "Carla Lim",
        "password": "student123",
        "role": "student",
        "class_code": "CS101",
    },
    {
        "username": "dan",
        "full_name": "Dan Reyes",
        "password": "student123",
        "role": "student",
        "class_code": "CS101",
    },
]

NEIGHBOR_KEYS = {
    "e": "wr",
    "t": "ry",
    "a": "sq",
    "o": "ip",
    "i": "uo",
    "n": "bm",
    "s": "ad",
    "r": "et",
    "l": "k;",
    "c": "xv",
    "d": "sf",
    "h": "gj",
    "u": "yi",
    "m": "n,",
    "p": "o[",
    "g": "fh",
    "y": "tu",
    ",": "m.",
    ".": ",/",
    ";": "l'",
    " ": "nbv",
}


def seed_sample_data(db):
    teacher_id = None
    for user in SAMPLE_USERS:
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
        if user["role"] == "instructor" and teacher_id is None:
            teacher_id = cursor.lastrowid
    db.execute("UPDATE texts SET created_by = ?", (teacher_id,))
    _seed_results(db, random.Random(42))
    db.commit()


def _seed_results(db, rng):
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
