import sqlite3
from contextlib import contextmanager
from pathlib import Path

from flask import current_app, g
from werkzeug.security import generate_password_hash


def connection():
    if "db" not in g:
        db = sqlite3.connect(current_app.config["DATABASE"], isolation_level=None, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        g.db = db
    return g.db


def close(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


@contextmanager
def transaction(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def prepare(db):
    schema = Path(__file__).with_name("schema.sql")
    db.execute("PRAGMA journal_mode = WAL")
    if db.execute("PRAGMA user_version").fetchone()[0] == 0:
        migrate_v1(db)
    db.executescript(schema.read_text(encoding="utf-8"))


def migrate_v1(db):
    # SQLite must rebuild a table to change a CHECK constraint. Keep the
    # child tables and their references to the original table name intact.
    db.execute("PRAGMA foreign_keys = OFF")
    try:
        with transaction(db):
            if db.execute("PRAGMA user_version").fetchone()[0] != 0:
                return
            existing = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'incidents'"
            ).fetchone()
            if existing:
                db.execute("""
                    CREATE TABLE incidents_v1 (
                        id INTEGER PRIMARY KEY,
                        session_id INTEGER NOT NULL REFERENCES sessions(id),
                        reporter TEXT NOT NULL REFERENCES users(username),
                        category TEXT NOT NULL CHECK (category IN ('room', 'stations')),
                        affected INTEGER NOT NULL CHECK (
                            (category = 'room' AND affected = 0)
                            OR (category = 'stations' AND affected > 0)
                        ),
                        description TEXT NOT NULL CHECK (length(description) BETWEEN 12 AND 500),
                        status TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'review', 'resolved')),
                        resolution TEXT CHECK (resolution IN ('restored', 'relocated', 'postponed')),
                        created INTEGER NOT NULL,
                        CHECK ((status = 'resolved') = (resolution IS NOT NULL))
                    )
                """)
                db.execute("""
                    INSERT INTO incidents_v1
                    SELECT id, session_id, reporter, category, affected, description, status,
                           resolution, created FROM incidents
                """)
                db.execute("DROP TABLE incidents")
                db.execute("ALTER TABLE incidents_v1 RENAME TO incidents")
                db.execute("""
                    CREATE UNIQUE INDEX one_active_incident ON incidents(session_id)
                    WHERE status != 'resolved'
                """)
                if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
                    raise sqlite3.IntegrityError("El esquema migrado contiene referencias inválidas.")
            db.execute("PRAGMA user_version = 1")
    finally:
        db.execute("PRAGMA foreign_keys = ON")


def seed(db, now):
    with transaction(db):
        if db.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            return False

        db.executemany("INSERT INTO users VALUES (?, ?, ?, ?)", [
            ("docencia", "Equipo docente", "reporter", generate_password_hash("AulaDemo2026!")),
            ("coordinacion", "Coordinación de laboratorios", "coordinator",
             generate_password_hash("AulaDemo2026!")),
        ])
        db.executemany("INSERT INTO rooms VALUES (?, ?, ?, ?)", [
            ("L-201", "Lab 201 · Redes", 28, 0), ("L-203", "Lab 203 · Desarrollo", 30, 0),
            ("L-305", "Lab 305 · Sistemas", 24, 0), ("F-101", "Aula flexible 101", 16, 1),
            ("F-102", "Aula flexible 102", 28, 1), ("F-103", "Aula flexible 103", 32, 1),
        ])
        first = (now // 300) * 300 + 45 * 60
        db.executemany("INSERT INTO sessions VALUES (?, ?, ?, ?, ?, ?)", [
            (1, "Práctica de Redes", "L-201", first, first + 5400, 24),
            (2, "Taller de Desarrollo Web", "L-203", first + 1800, first + 7200, 26),
            (3, "Laboratorio de Sistemas", "L-305", first + 9000, first + 14400, 18),
            (4, "Proyecto de Software", "L-203", first + 86400, first + 91800, 25),
        ])
        db.execute(
            "INSERT INTO room_blocks (room_id, starts, ends) VALUES (?, ?, ?)",
            ("F-103", first - 900, first + 6300),
        )
        return True
