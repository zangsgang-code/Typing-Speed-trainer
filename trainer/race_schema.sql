CREATE TABLE IF NOT EXISTS races (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT UNIQUE NOT NULL,
    host_id INTEGER REFERENCES users (id) ON DELETE SET NULL,
    kind TEXT NOT NULL CHECK (kind IN ('room', 'ai')),
    difficulty TEXT,
    level TEXT NOT NULL,
    text_id INTEGER REFERENCES texts (id) ON DELETE SET NULL,
    target_text TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'waiting' CHECK (status IN ('waiting', 'running', 'finished')),
    created_ts REAL NOT NULL,
    starts_at REAL,
    ends_at REAL,
    finished_at REAL,
    next_code TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS race_players (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    race_id INTEGER NOT NULL REFERENCES races (id) ON DELETE CASCADE,
    user_id INTEGER REFERENCES users (id) ON DELETE CASCADE,
    bot_name TEXT,
    bot_wpm REAL,
    bot_accuracy REAL,
    typed_chars INTEGER NOT NULL DEFAULT 0,
    progress INTEGER NOT NULL DEFAULT 0,
    mistakes INTEGER NOT NULL DEFAULT 0,
    updated_at REAL,
    finished_at REAL,
    wpm REAL,
    accuracy REAL,
    joined_at REAL NOT NULL,
    UNIQUE (race_id, user_id)
);

CREATE INDEX IF NOT EXISTS idx_races_code ON races (code);
CREATE INDEX IF NOT EXISTS idx_race_players_race ON race_players (race_id);
CREATE INDEX IF NOT EXISTS idx_race_players_user ON race_players (user_id);
