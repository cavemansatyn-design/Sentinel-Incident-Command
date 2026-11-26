import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone


def now():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def database(write=False):
    conn = sqlite3.connect(os.getenv("SENTINEL_DB", "sentinel.sqlite3"), timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        if write:
            conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def initialize():
    with database() as db:
        db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS incidents (
            id TEXT PRIMARY KEY, created TEXT NOT NULL, revision INTEGER NOT NULL,
            status TEXT NOT NULL, provider TEXT, finding TEXT
        );
        CREATE TABLE IF NOT EXISTS observations (
            id INTEGER PRIMARY KEY, incident TEXT NOT NULL REFERENCES incidents(id),
            observed TEXT NOT NULL, phase TEXT NOT NULL, service TEXT NOT NULL,
            status INTEGER NOT NULL, message TEXT NOT NULL, duration_ms REAL NOT NULL,
            trace TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS observations_incident ON observations(incident,id);
        CREATE TABLE IF NOT EXISTS proposals (
            id TEXT PRIMARY KEY, incident TEXT NOT NULL REFERENCES incidents(id),
            state TEXT NOT NULL, digest TEXT NOT NULL, payload TEXT NOT NULL,
            expires TEXT NOT NULL, approver TEXT
        );
        CREATE UNIQUE INDEX IF NOT EXISTS active_proposal ON proposals(incident)
            WHERE state IN ('proposed', 'approved', 'executing');
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY, incident TEXT REFERENCES incidents(id),
            created TEXT NOT NULL, actor TEXT NOT NULL, kind TEXT NOT NULL, detail TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS events_incident ON events(incident,id);
        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY, title TEXT NOT NULL, checksum TEXT NOT NULL UNIQUE,
            body TEXT NOT NULL, created TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS benchmarks (
            id INTEGER PRIMARY KEY, created TEXT NOT NULL, result TEXT NOT NULL
        );
        """)
        columns = {row["name"] for row in db.execute("PRAGMA table_info(incidents)")}
        if "investigation_attempt" not in columns:
            db.execute("ALTER TABLE incidents ADD COLUMN investigation_attempt TEXT")
        if "runbook_references" not in columns:
            db.execute("ALTER TABLE incidents ADD COLUMN runbook_references TEXT")
        # A previous process may have died with an in-flight operation. Fail closed.
        db.execute("UPDATE incidents SET status='failed' WHERE status='running'")
        db.execute("UPDATE proposals SET state='uncertain' WHERE state='executing'")


def event(db, incident, actor, kind, detail):
    db.execute(
        "INSERT INTO events(incident,created,actor,kind,detail) VALUES(?,?,?,?,?)",
        (incident, now(), actor, kind, json.dumps(detail)),
    )


def rows(db, sql, args=()):
    return [dict(row) for row in db.execute(sql, args)]
