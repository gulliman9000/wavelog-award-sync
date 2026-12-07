
from pathlib import Path
import sqlite3

from contextlib import contextmanager
from typing import Iterator


SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER NOT NULL
);

INSERT INTO schema_version (version)
SELECT 1
WHERE NOT EXISTS (SELECT 1 FROM schema_version);


CREATE TABLE IF NOT EXISTS submission_batches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    award TEXT NOT NULL CHECK (award IN ('WWFF', 'POTA', 'SOTA')),
    destination TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'exported', 'submitted', 'failed')),
    created_at TEXT NOT NULL DEFAULT (
        strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
    ),
    exported_at TEXT,
    submitted_at TEXT,
    external_id TEXT,
    notes TEXT
);


CREATE TABLE IF NOT EXISTS submission_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id INTEGER NOT NULL,
    wavelog_qso_id INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT (
        strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
    ),

    FOREIGN KEY (batch_id) REFERENCES submission_batches(id)
        ON DELETE CASCADE,

    UNIQUE (batch_id, wavelog_qso_id)
);


CREATE INDEX IF NOT EXISTS idx_submission_batches_status
    ON submission_batches (status);

CREATE INDEX IF NOT EXISTS idx_submission_batches_award_destination
    ON submission_batches (award, destination);

CREATE INDEX IF NOT EXISTS idx_submission_items_wavelog_qso_id
    ON submission_items (wavelog_qso_id);
"""


class Database:
    """SQLite database interface for Wavelog Award Sync."""

    def __init__(self, path: str | Path):
        self.path = str(path)

    def connect(self) -> sqlite3.Connection:
        """Open a configured database connection."""
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    def initialize(self) -> None:
        """Create the database and its tables if they do not exist."""
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)

        connection = self.connect()

        try:
            if self.path != ":memory:":
                connection.execute("PRAGMA journal_mode = WAL")

            connection.executescript(SCHEMA)
            connection.commit()
        finally:
            connection.close()

    @contextmanager
    def session(self) -> Iterator[sqlite3.Connection]:
        """Provide a connection that commits or rolls back and always closes."""
        connection = self.connect()

        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
