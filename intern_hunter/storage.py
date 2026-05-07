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

# v2에서 추가된 컬럼들 — 기존 DB에는 ALTER TABLE로 채워 넣음.
EXTRA_COLUMNS = {
    "body_status": "TEXT DEFAULT 'raw'",
    "route": "TEXT DEFAULT 'drop'",
    "fit_score": "INTEGER DEFAULT 0",
    "role_score": "INTEGER DEFAULT 0",
    "eligibility_score": "INTEGER DEFAULT 0",
    "negative_score": "INTEGER DEFAULT 0",
    "body_enriched_at": "TEXT",
    "last_seen_at": "TEXT",
}


@contextmanager
def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def ensure_columns():
    with connect() as conn:
        existing = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(jobs)").fetchall()
        }
        for name, ddl in EXTRA_COLUMNS.items():
            if name not in existing:
                conn.execute(f"ALTER TABLE jobs ADD COLUMN {name} {ddl}")


def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with connect() as conn:
        conn.executescript(SCHEMA)
    ensure_columns()


def get_job(source: str, source_id: str):
    with connect() as conn:
        return conn.execute(
            "SELECT * FROM jobs WHERE source = ? AND source_id = ?",
            (source, source_id),
        ).fetchone()


def save_job(job: dict) -> bool:
    """Insert new or update existing. Returns True iff newly inserted."""
    defaults = {
        "company": "",
        "location": "",
        "posted_at": None,
        "deadline": None,
        "raw_text": "",
        "score": 0,
        "why_matched": "",
        "body_status": "raw",
        "route": "drop",
        "fit_score": 0,
        "role_score": 0,
        "eligibility_score": 0,
        "negative_score": 0,
        "body_enriched_at": None,
    }
    data = {**defaults, **job}

    with connect() as conn:
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO jobs
                (source, source_id, company, title, url, location,
                 posted_at, deadline, raw_text, score, why_matched,
                 body_status, route, fit_score, role_score,
                 eligibility_score, negative_score, body_enriched_at,
                 last_seen_at)
            VALUES
                (:source, :source_id, :company, :title, :url, :location,
                 :posted_at, :deadline, :raw_text, :score, :why_matched,
                 :body_status, :route, :fit_score, :role_score,
                 :eligibility_score, :negative_score, :body_enriched_at,
                 CURRENT_TIMESTAMP)
            """,
            data,
        )
        is_new = cur.rowcount > 0

        if not is_new:
            conn.execute(
                """
                UPDATE jobs SET
                    company = :company,
                    title = :title,
                    url = :url,
                    location = :location,
                    deadline = :deadline,
                    raw_text = :raw_text,
                    score = :score,
                    why_matched = :why_matched,
                    body_status = :body_status,
                    route = :route,
                    fit_score = :fit_score,
                    role_score = :role_score,
                    eligibility_score = :eligibility_score,
                    negative_score = :negative_score,
                    body_enriched_at = :body_enriched_at,
                    last_seen_at = CURRENT_TIMESTAMP
                WHERE source = :source
                  AND source_id = :source_id
                """,
                data,
            )

        return is_new


# v1 호환 alias
upsert_job = save_job
