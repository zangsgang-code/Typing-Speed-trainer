DROP TABLE IF EXISTS pipeline_rejects;
DROP TABLE IF EXISTS pipeline_stages;
DROP TABLE IF EXISTS pipeline_runs;
DROP TABLE IF EXISTS race_players;
DROP TABLE IF EXISTS races;
DROP TABLE IF EXISTS char_errors;
DROP TABLE IF EXISTS results;
DROP TABLE IF EXISTS texts;
DROP TABLE IF EXISTS users;

CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    full_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('student', 'instructor')),
    class_code TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE texts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    level TEXT NOT NULL CHECK (level IN ('beginner', 'intermediate', 'advanced')),
    content TEXT NOT NULL,
    created_by INTEGER REFERENCES users (id) ON DELETE SET NULL,
    source TEXT NOT NULL DEFAULT 'built-in',
    attribution TEXT,
    difficulty REAL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    text_id INTEGER REFERENCES texts (id) ON DELETE SET NULL,
    mode TEXT NOT NULL CHECK (mode IN ('practice', 'test')),
    level TEXT NOT NULL,
    duration_seconds INTEGER,
    elapsed_seconds REAL NOT NULL,
    typed_chars INTEGER NOT NULL,
    correct_chars INTEGER NOT NULL,
    error_count INTEGER NOT NULL,
    wpm REAL NOT NULL,
    raw_wpm REAL NOT NULL,
    accuracy REAL NOT NULL,
    target_text TEXT,
    typed_text TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE char_errors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    result_id INTEGER NOT NULL REFERENCES results (id) ON DELETE CASCADE,
    expected_char TEXT NOT NULL,
    typed_char TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 1
);

CREATE INDEX idx_results_user ON results (user_id, created_at);
CREATE INDEX idx_char_errors_result ON char_errors (result_id);
