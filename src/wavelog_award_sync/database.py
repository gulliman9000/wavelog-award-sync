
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


CREATE TABLE IF NOT EXISTS qsos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    callsign TEXT NOT NULL,
    qso_date TEXT NOT NULL,
    time_on TEXT NOT NULL,
    band TEXT NOT NULL,
    mode TEXT NOT NULL,
    frequency TEXT,
    raw_adif TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (
        strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
    ),
    updated_at TEXT NOT NULL DEFAULT (
        strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
    )
);


CREATE TABLE IF NOT EXISTS activations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    award TEXT NOT NULL CHECK (award IN ('WWFF', 'POTA', 'SOTA')),
    reference TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT,
    station_callsign TEXT,
    notes TEXT,
    created_at TEXT NOT NULL DEFAULT (
        strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
    )
);


CREATE TABLE IF NOT EXISTS award_references (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    qso_id INTEGER NOT NULL,
    award TEXT NOT NULL CHECK (award IN ('WWFF', 'POTA', 'SOTA')),
    hunter_reference TEXT,
    activator_reference TEXT,
    activation_id INTEGER,
    created_at TEXT NOT NULL DEFAULT (
        strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
    ),
    updated_at TEXT NOT NULL DEFAULT (
        strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
    ),

    FOREIGN KEY (qso_id) REFERENCES qsos(id) ON DELETE CASCADE,
    FOREIGN KEY (activation_id) REFERENCES activations(id)
        ON DELETE SET NULL,

    UNIQUE (qso_id, award),

    CHECK (
        hunter_reference IS NOT NULL
        OR activator_reference IS NOT NULL
    )
);


CREATE TABLE IF NOT EXISTS qso_sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    qso_id INTEGER NOT NULL,
    source TEXT NOT NULL,
    source_record_id TEXT,
    imported_at TEXT NOT NULL DEFAULT (
        strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
    ),

    FOREIGN KEY (qso_id) REFERENCES qsos(id) ON DELETE CASCADE,

    UNIQUE (source, source_record_id)
);


CREATE TABLE IF NOT EXISTS submission_batches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    award TEXT NOT NULL CHECK (award IN ('WWFF', 'POTA', 'SOTA')),
    destination TEXT NOT NULL,
    activation_id INTEGER,
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'exported', 'submitted', 'failed')),
    created_at TEXT NOT NULL DEFAULT (
        strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
    ),
    submitted_at TEXT,
    external_id TEXT,
    notes TEXT,

    FOREIGN KEY (activation_id) REFERENCES activations(id)
        ON DELETE SET NULL
);


CREATE TABLE IF NOT EXISTS submission_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id INTEGER NOT NULL,
    award_reference_id INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT (
        strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
    ),

    FOREIGN KEY (batch_id) REFERENCES submission_batches(id)
        ON DELETE CASCADE,
    FOREIGN KEY (award_reference_id)
        REFERENCES award_references(id) ON DELETE CASCADE,

    UNIQUE (batch_id, award_reference_id)
);


CREATE INDEX IF NOT EXISTS idx_qsos_callsign_date
    ON qsos (callsign, qso_date);

CREATE INDEX IF NOT EXISTS idx_qsos_date
    ON qsos (qso_date);

CREATE INDEX IF NOT EXISTS idx_award_references_award
    ON award_references (award);

CREATE INDEX IF NOT EXISTS idx_activations_award_reference
    ON activations (award, reference);

CREATE INDEX IF NOT EXISTS idx_submission_batches_status
    ON submission_batches (status);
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