"""SQLite: chiqarilgan mavzular va suhbat tarixi."""
import sqlite3
import time
from pathlib import Path

DB = Path(__file__).parent / "agent.db"


def _conn():
    c = sqlite3.connect(DB)
    c.execute(
        "CREATE TABLE IF NOT EXISTS posts (id INTEGER PRIMARY KEY, kind TEXT, topic TEXT, ts REAL)"
    )
    c.execute(
        "CREATE TABLE IF NOT EXISTS chat (id INTEGER PRIMARY KEY, chat_id TEXT, role TEXT, text TEXT, ts REAL)"
    )
    c.execute(
        "CREATE TABLE IF NOT EXISTS owner_reply (chat_id TEXT PRIMARY KEY, ts REAL)"
    )
    return c


def add_post(kind: str, topic: str):
    with _conn() as c:
        c.execute("INSERT INTO posts (kind, topic, ts) VALUES (?,?,?)", (kind, topic, time.time()))


def recent_topics(kind: str, n: int = 25) -> list[str]:
    with _conn() as c:
        rows = c.execute(
            "SELECT topic FROM posts WHERE kind=? ORDER BY id DESC LIMIT ?", (kind, n)
        ).fetchall()
    return [r[0] for r in rows]


def add_message(chat_id, role: str, text: str):
    with _conn() as c:
        c.execute(
            "INSERT INTO chat (chat_id, role, text, ts) VALUES (?,?,?,?)",
            (str(chat_id), role, text, time.time()),
        )


def history(chat_id, n: int = 12) -> list[dict]:
    with _conn() as c:
        rows = c.execute(
            "SELECT role, text FROM chat WHERE chat_id=? ORDER BY id DESC LIMIT ?",
            (str(chat_id), n),
        ).fetchall()
    return [{"role": r, "content": t} for r, t in reversed(rows)]


def mark_owner_reply(chat_id):
    with _conn() as c:
        c.execute(
            "INSERT OR REPLACE INTO owner_reply (chat_id, ts) VALUES (?,?)",
            (str(chat_id), time.time()),
        )


def hours_since_owner_reply(chat_id) -> float | None:
    with _conn() as c:
        row = c.execute(
            "SELECT ts FROM owner_reply WHERE chat_id=?", (str(chat_id),)
        ).fetchone()
    return None if not row else (time.time() - row[0]) / 3600
