CREATE TABLE IF NOT EXISTS pipeline_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('done', 'failed')),
    records_in INTEGER NOT NULL DEFAULT 0,
    records_out INTEGER NOT NULL DEFAULT 0,
    rejected INTEGER NOT NULL DEFAULT 0,
    started_at TEXT NOT NULL,
    duration_ms REAL NOT NULL DEFAULT 0,
    triggered_by INTEGER REFERENCES users (id) ON DELETE SET NULL,
    dry_run INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS pipeline_stages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES pipeline_runs (id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    name TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('done', 'failed', 'skipped')),
    records_in INTEGER NOT NULL DEFAULT 0,
    records_out INTEGER NOT NULL DEFAULT 0,
    rejected INTEGER NOT NULL DEFAULT 0,
    duration_ms REAL NOT NULL DEFAULT 0,
    message TEXT
);

CREATE TABLE IF NOT EXISTS pipeline_rejects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES pipeline_runs (id) ON DELETE CASCADE,
    stage TEXT NOT NULL,
    row_number INTEGER,
    title TEXT,
    reason TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_pipeline_stages_run ON pipeline_stages (run_id);
CREATE INDEX IF NOT EXISTS idx_pipeline_rejects_run ON pipeline_rejects (run_id);
