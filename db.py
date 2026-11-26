"""SQLite-хранилище: пользователи, сессии, словарь ученика, служебные настройки."""
import datetime as dt
import json
import sqlite3

from config import DB_PATH

_conn: sqlite3.Connection | None = None


def get_conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _conn = sqlite3.connect(DB_PATH)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA journal_mode=WAL")
    return _conn


def init_db() -> None:
    c = get_conn()
    c.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            user_id    INTEGER PRIMARY KEY,
            username   TEXT,
            first_name TEXT,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS sessions (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id        INTEGER,
            sent_at        REAL,
            lesson_id      INTEGER,
            words          TEXT,
            quiz           TEXT,
            quiz_points    INTEGER,
            writing_text   TEXT,
            writing_ok     INTEGER,
            writing_points INTEGER,
            total          INTEGER,
            ai_used        INTEGER DEFAULT 0,
            finished       INTEGER DEFAULT 0,
            created_at     TEXT,
            finished_at    TEXT
        );
        CREATE TABLE IF NOT EXISTS vocab (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id       INTEGER,
            word          TEXT,
            transcription TEXT,
            translation   TEXT,
            quiz_ok       INTEGER,
            sent_at       TEXT
        );
        CREATE TABLE IF NOT EXISTS word_progress (
            user_id        INTEGER NOT NULL,
            word           TEXT NOT NULL,
            review_due     TEXT NOT NULL,
            review_level   INTEGER NOT NULL DEFAULT 0,
            correct_streak INTEGER NOT NULL DEFAULT 0,
            last_answer_at TEXT,
            PRIMARY KEY (user_id, word)
        );
        CREATE TABLE IF NOT EXISTS mistake_topics (
            user_id      INTEGER NOT NULL,
            topic        TEXT NOT NULL,
            mistakes     INTEGER NOT NULL DEFAULT 0,
            last_seen_at TEXT NOT NULL,
            PRIMARY KEY (user_id, topic)
        );
        CREATE TABLE IF NOT EXISTS kv (
            key   TEXT PRIMARY KEY,
            value TEXT
        );
        """
    )
    c.commit()


# --- пользователи ---

def upsert_user(user_id: int, username: str | None, first_name: str | None) -> None:
    c = get_conn()
    c.execute(
        "INSERT INTO users (user_id, username, first_name, created_at) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(user_id) DO UPDATE SET username = COALESCE(?, username), "
        "first_name = COALESCE(?, first_name)",
        (user_id, username, first_name, dt.datetime.now().isoformat(timespec="seconds"),
         username, first_name),
    )
    c.commit()


def all_users() -> list[int]:
    rows = get_conn().execute("SELECT user_id FROM users").fetchall()
    return [r["user_id"] for r in rows]


def delete_user_data(user_id: int) -> int:
    """Полное удаление данных пользователя (команда /forget). Возвращает число сессий."""
    c = get_conn()
    cur = c.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    deleted = cur.rowcount
    c.execute("DELETE FROM vocab WHERE user_id = ?", (user_id,))
    c.execute("DELETE FROM word_progress WHERE user_id = ?", (user_id,))
    c.execute("DELETE FROM mistake_topics WHERE user_id = ?", (user_id,))
    c.execute("DELETE FROM users WHERE user_id = ?", (user_id,))
    c.commit()
    return max(deleted, 0)


# --- сессии ---

def start_session(user_id: int, sent_at: float) -> int:
    c = get_conn()
    cur = c.execute(
        "INSERT INTO sessions (user_id, sent_at, created_at) VALUES (?, ?, ?)",
        (user_id, sent_at, dt.datetime.now().isoformat(timespec="seconds")),
    )
    c.commit()
    return int(cur.lastrowid)


def save_session_result(
    session_id: int, lesson_id: int, words: list[dict], quiz: list[dict],
    quiz_points: int, writing_text: str, writing_ok: bool, writing_points: int,
    total: int, ai_used: bool,
) -> None:
    c = get_conn()
    c.execute(
        """
        UPDATE sessions SET lesson_id = ?, words = ?, quiz = ?, quiz_points = ?,
        writing_text = ?, writing_ok = ?, writing_points = ?, total = ?, ai_used = ?,
        finished = 1, finished_at = ? WHERE id = ?
        """,
        (lesson_id, json.dumps(words, ensure_ascii=False), json.dumps(quiz, ensure_ascii=False),
         quiz_points, writing_text, int(writing_ok), writing_points, total, int(ai_used),
         dt.datetime.now().isoformat(timespec="seconds"), session_id),
    )
    c.commit()


def mark_skipped(session_id: int) -> None:
    c = get_conn()
    c.execute(
        "UPDATE sessions SET finished = 1, total = COALESCE(total, 0), finished_at = ? WHERE id = ?",
        (dt.datetime.now().isoformat(timespec="seconds"), session_id),
    )
    c.commit()


# --- словарь ученика ---

def add_vocab(user_id: int, word: str, transcription: str, translation: str) -> None:
    c = get_conn()
    exists = c.execute(
        "SELECT 1 FROM vocab WHERE user_id = ? AND word = ? LIMIT 1", (user_id, word)
    ).fetchone()
    if not exists:
        c.execute(
            "INSERT INTO vocab (user_id, word, transcription, translation, sent_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, word, transcription, translation, dt.datetime.now().isoformat(timespec="seconds")),
        )
    # Separate progress table keeps old installations compatible and prevents duplicate words.
    c.execute(
        "INSERT OR IGNORE INTO word_progress (user_id, word, review_due) VALUES (?, ?, ?)",
        (user_id, word, dt.date.today().isoformat()),
    )
    c.commit()


def set_vocab_quiz_ok(user_id: int, word: str, ok: bool) -> None:
    c = get_conn()
    c.execute(
        "UPDATE vocab SET quiz_ok = ? WHERE user_id = ? AND word = ?",
        (int(ok), user_id, word),
    )
    c.commit()


def record_vocab_result(user_id: int, word: str, ok: bool) -> None:
    """Update a personal spaced-repetition schedule after a vocabulary answer."""
    c = get_conn()
    today = dt.date.today()
    c.execute(
        "INSERT OR IGNORE INTO word_progress (user_id, word, review_due) VALUES (?, ?, ?)",
        (user_id, word, today.isoformat()),
    )
    row = c.execute(
        "SELECT review_level, correct_streak FROM word_progress WHERE user_id = ? AND word = ?",
        (user_id, word),
    ).fetchone()
    if ok:
        level = min(int(row["review_level"]) + 1, 5)
        # 1, 3, 7, 14 and 30-day intervals: difficult words return sooner.
        days = (1, 3, 7, 14, 30)[level - 1]
        streak = int(row["correct_streak"]) + 1
    else:
        level, days, streak = 0, 1, 0
    c.execute(
        "UPDATE word_progress SET review_due = ?, review_level = ?, correct_streak = ?, "
        "last_answer_at = ? WHERE user_id = ? AND word = ?",
        ((today + dt.timedelta(days=days)).isoformat(), level, streak,
         dt.datetime.now().isoformat(timespec="seconds"), user_id, word),
    )
    c.commit()


def seen_words(user_id: int) -> set[str]:
    rows = get_conn().execute("SELECT word FROM vocab WHERE user_id = ?", (user_id,)).fetchall()
    return {r["word"] for r in rows}


def random_seen_words(user_id: int, limit: int) -> list[dict]:
    rows = get_conn().execute(
        "SELECT word, translation FROM vocab WHERE user_id = ? ORDER BY RANDOM() LIMIT ?",
        (user_id, limit),
    ).fetchall()
    return [dict(r) for r in rows]


def due_review_words(user_id: int, limit: int = 5) -> list[dict]:
    """Words due today, ordered by the ones that have waited the longest."""
    c = get_conn()
    today = dt.date.today().isoformat()
    rows = c.execute(
        """
        SELECT v.word, v.translation, p.review_level
        FROM word_progress p
        JOIN vocab v ON v.user_id = p.user_id AND v.word = p.word
        WHERE p.user_id = ? AND p.review_due <= ?
          AND v.id = (SELECT MIN(v2.id) FROM vocab v2
                      WHERE v2.user_id = v.user_id AND v2.word = v.word)
        ORDER BY p.review_due ASC, p.review_level ASC
        LIMIT ?
        """,
        (user_id, today, limit),
    ).fetchall()
    return [dict(r) for r in rows]


# --- статистика ---

def get_stats(user_id: int) -> dict:
    c = get_conn()
    r = c.execute(
        """
        SELECT COUNT(*)                     AS done,
               COALESCE(SUM(total), 0)      AS points,
               COALESCE(AVG(quiz_points), 0) AS avg_quiz,
               COALESCE(SUM(writing_ok), 0) AS writing_ok
        FROM sessions WHERE user_id = ? AND finished = 1
        """,
        (user_id,),
    ).fetchone()
    v = c.execute(
        "SELECT COUNT(DISTINCT word) AS words FROM vocab WHERE user_id = ?", (user_id,)
    ).fetchone()
    mastered = c.execute(
        "SELECT COUNT(*) AS words_mastered FROM word_progress "
        "WHERE user_id = ? AND review_level >= 3",
        (user_id,),
    ).fetchone()
    return {**dict(r), **dict(v), **dict(mastered)}


# --- weak grammar topics and weekly report ---

def record_mistake(user_id: int, topic: str) -> None:
    c = get_conn()
    c.execute(
        "INSERT INTO mistake_topics (user_id, topic, mistakes, last_seen_at) VALUES (?, ?, 1, ?) "
        "ON CONFLICT(user_id, topic) DO UPDATE SET mistakes = mistakes + 1, last_seen_at = excluded.last_seen_at",
        (user_id, topic, dt.datetime.now().isoformat(timespec="seconds")),
    )
    c.commit()


def weak_topics(user_id: int, limit: int = 3) -> list[dict]:
    rows = get_conn().execute(
        "SELECT topic, mistakes FROM mistake_topics WHERE user_id = ? "
        "ORDER BY mistakes DESC, last_seen_at DESC LIMIT ?",
        (user_id, limit),
    ).fetchall()
    return [dict(r) for r in rows]


def weekly_summary(user_id: int) -> dict:
    """Small, privacy-friendly progress summary for the last seven days."""
    since = (dt.datetime.now() - dt.timedelta(days=7)).isoformat(timespec="seconds")
    c = get_conn()
    sessions = c.execute(
        "SELECT COUNT(*) AS done, COALESCE(SUM(total), 0) AS points, "
        "COALESCE(AVG(quiz_points), 0) AS avg_quiz "
        "FROM sessions WHERE user_id = ? AND finished = 1 AND finished_at >= ?",
        (user_id, since),
    ).fetchone()
    words = c.execute(
        "SELECT COUNT(DISTINCT word) AS new_words FROM vocab WHERE user_id = ? AND sent_at >= ?",
        (user_id, since),
    ).fetchone()
    return {**dict(sessions), **dict(words), "weak_topics": weak_topics(user_id)}


def get_top(limit: int = 10) -> list[dict]:
    rows = get_conn().execute(
        """
        SELECT s.user_id,
               COALESCE(u.first_name, u.username, 'ученик ' || s.user_id) AS name,
               SUM(s.total) AS points,
               COUNT(*)     AS done
        FROM sessions s LEFT JOIN users u ON u.user_id = s.user_id
        WHERE s.finished = 1
        GROUP BY s.user_id
        ORDER BY points DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


# --- служебное хранилище расписания (key/value) ---

def kv_get(key: str, default: str | None = None) -> str | None:
    row = get_conn().execute("SELECT value FROM kv WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def kv_set(key: str, value: str) -> None:
    c = get_conn()
    c.execute(
        "INSERT INTO kv (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )
    c.commit()
