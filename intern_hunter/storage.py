import sqlite3
from contextlib import contextmanager
from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    source_id TEXT NOT NULL,
    company TEXT,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    location TEXT,
    posted_at TEXT,
    deadline TEXT,
    raw_text TEXT,
    score INTEGER,
    why_matched TEXT,
    status TEXT DEFAULT 'new',
    first_seen_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(source, source_id)
);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
CREATE INDEX IF NOT EXISTS idx_jobs_score ON jobs(score);
"""


def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with connect() as conn:
        conn.executescript(SCHEMA)


@contextmanager
def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def upsert_job(job: dict) -> bool:
    """Insert job if (source, source_id) is new. Returns True if newly inserted."""
    with connect() as conn:
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO jobs
                (source, source_id, company, title, url, location,
                 posted_at, deadline, raw_text, score, why_matched)
            VALUES (:source, :source_id, :company, :title, :url, :location,
                    :posted_at, :deadline, :raw_text, :score, :why_matched)
            """,
            job,
        )
        return cur.rowcount > 0
