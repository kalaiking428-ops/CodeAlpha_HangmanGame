"""SQLite persistence layer for users, Hangman word bank, match history, and audit trail."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
WEB_DATA_DIR = PROJECT_ROOT / "web_data"
DB_PATH = WEB_DATA_DIR / "hangman_platform.db"


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def hash_password(password: str, salt: str | None = None) -> str:
    salt_hex = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_hex.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt_hex}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, salt_hex, expected_hex = stored_hash.split("$", 2)
    except ValueError:
        return False
    if scheme != "pbkdf2_sha256":
        return False
    candidate = hash_password(password, salt=salt_hex).split("$", 2)[2]
    return hmac.compare_digest(candidate, expected_hex)


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or Path(os.environ.get("HANGMAN_DB_PATH", str(DB_PATH)))
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: Path | None = None) -> None:
    conn = get_connection(db_path)
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('user', 'admin')),
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                last_login TEXT
            );

            CREATE TABLE IF NOT EXISTS words (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                word TEXT UNIQUE NOT NULL,
                category TEXT NOT NULL,
                hint TEXT NOT NULL,
                pack TEXT NOT NULL CHECK(pack IN ('classic', 'extended')),
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS games (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                username TEXT NOT NULL,
                secret_word TEXT NOT NULL,
                category TEXT NOT NULL,
                hint TEXT NOT NULL,
                pack TEXT NOT NULL,
                guessed_json TEXT NOT NULL,
                wrong_guesses INTEGER NOT NULL DEFAULT 0,
                used_hint INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL CHECK(status IN ('playing', 'won', 'lost')),
                score INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                finished_at TEXT,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor TEXT NOT NULL,
                action TEXT NOT NULL,
                details TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )

        for uname, full_name, email, pwd, role in (
            ("admin", "Game Master Admin", "admin@hangman-ai.local", "Admin@123", "admin"),
            ("user", "Player One", "user@hangman-ai.local", "User@123", "user"),
        ):
            if conn.execute("SELECT id FROM users WHERE username = ?", (uname,)).fetchone() is None:
                conn.execute(
                    "INSERT INTO users (username, full_name, email, password_hash, role, is_active, created_at) VALUES (?, ?, ?, ?, ?, 1, ?)",
                    (uname, full_name, email, hash_password(pwd), role, utc_now()),
                )

        seed_words = [
            ("python", "Programming", "Popular snake-named programming language", "classic"),
            ("coding", "Programming", "Writing instructions for computers", "classic"),
            ("alpha", "CodeAlpha", "First letter of the Greek alphabet", "classic"),
            ("intern", "Career", "Student gaining practical industry experience", "classic"),
            ("logic", "CS Core", "Reasoning behind algorithms and conditions", "classic"),
            ("fastapi", "Web Tech", "Modern high-speed Python web framework", "extended"),
            ("sqlite", "Database", "Lightweight serverless SQL database engine", "extended"),
            ("matrix", "Math / AI", "2D rectangular array of numbers", "extended"),
            ("network", "Systems", "Interconnected computers sharing data", "extended"),
            ("compiler", "CS Core", "Translates source code into machine code", "extended"),
            ("variable", "Programming", "Named container storing a data value", "extended"),
            ("function", "Programming", "Reusable block of code with parameters", "extended"),
        ]
        for word, cat, hint, pack in seed_words:
            if conn.execute("SELECT id FROM words WHERE word = ?", (word,)).fetchone() is None:
                conn.execute(
                    "INSERT INTO words (word, category, hint, pack, is_active, created_at) VALUES (?, ?, ?, ?, 1, ?)",
                    (word, cat, hint, pack, utc_now()),
                )
        conn.commit()
    finally:
        conn.close()


def log_audit(actor: str, action: str, details: str, db_path: Path | None = None) -> None:
    conn = get_connection(db_path)
    try:
        conn.execute(
            "INSERT INTO audit_logs (actor, action, details, created_at) VALUES (?, ?, ?, ?)",
            (actor, action, details, utc_now()),
        )
        conn.commit()
    finally:
        conn.close()


def authenticate_user(username: str, password: str, db_path: Path | None = None) -> dict | None:
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT * FROM users WHERE LOWER(username) = LOWER(?)", (username.strip(),)).fetchone()
        if row is None or not int(row["is_active"]):
            return None
        if not verify_password(password, row["password_hash"]):
            return None
        conn.execute("UPDATE users SET last_login = ? WHERE id = ?", (utc_now(), row["id"]))
        conn.commit()
        u = dict(row)
        u.pop("password_hash", None)
        return u
    finally:
        conn.close()


def get_user_by_id(user_id: int, db_path: Path | None = None) -> dict | None:
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            "SELECT id, username, full_name, email, role, is_active, created_at, last_login FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        return dict(row) if row and int(row["is_active"]) else None
    finally:
        conn.close()


def create_user(
    username: str,
    full_name: str,
    email: str,
    password: str,
    role: str = "user",
    db_path: Path | None = None,
) -> dict:
    if role not in {"user", "admin"}:
        raise ValueError("Role must be 'user' or 'admin'")
    conn = get_connection(db_path)
    try:
        cur = conn.execute(
            "INSERT INTO users (username, full_name, email, password_hash, role, is_active, created_at) VALUES (?, ?, ?, ?, ?, 1, ?)",
            (username.strip(), full_name.strip(), email.strip(), hash_password(password), role, utc_now()),
        )
        conn.commit()
        return get_user_by_id(int(cur.lastrowid), db_path=db_path)  # type: ignore[return-value]
    finally:
        conn.close()


def get_active_words(pack: str = "all", db_path: Path | None = None) -> list[dict]:
    conn = get_connection(db_path)
    try:
        if pack == "classic":
            rows = conn.execute("SELECT * FROM words WHERE is_active = 1 AND pack = 'classic'").fetchall()
        else:
            rows = conn.execute("SELECT * FROM words WHERE is_active = 1").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_user_games(user_id: int, limit: int = 50, db_path: Path | None = None) -> list[dict]:
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT id, user_id, username, secret_word, category, pack, wrong_guesses,
                   used_hint, status, score, created_at, finished_at
            FROM games
            WHERE user_id = ? AND status != 'playing'
            ORDER BY id DESC
            LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_leaderboard(limit: int = 10, db_path: Path | None = None) -> list[dict]:
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT username,
                   COUNT(*) AS games_played,
                   SUM(CASE WHEN status = 'won' THEN 1 ELSE 0 END) AS wins,
                   SUM(score) AS total_score
            FROM games
            WHERE status != 'playing'
            GROUP BY username
            ORDER BY total_score DESC, wins DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_admin_snapshot(db_path: Path | None = None) -> dict:
    conn = get_connection(db_path)
    try:
        users = [
            dict(r)
            for r in conn.execute(
                "SELECT id, username, full_name, email, role, is_active, created_at, last_login FROM users ORDER BY id ASC"
            ).fetchall()
        ]
        words = [dict(r) for r in conn.execute("SELECT * FROM words ORDER BY pack ASC, id ASC").fetchall()]
        games = [
            dict(r)
            for r in conn.execute(
                "SELECT id, user_id, username, secret_word, category, pack, wrong_guesses, used_hint, status, score, created_at, finished_at FROM games ORDER BY id DESC LIMIT 200"
            ).fetchall()
        ]
        audits = [
            dict(r)
            for r in conn.execute("SELECT id, actor, action, details, created_at FROM audit_logs ORDER BY id DESC LIMIT 80").fetchall()
        ]
        finished = [g for g in games if g["status"] != "playing"]
        wins = sum(1 for g in finished if g["status"] == "won")
        return {
            "users": users,
            "words": words,
            "games": games,
            "audit_logs": audits,
            "stats": {
                "total_users": len(users),
                "active_users": sum(1 for u in users if int(u["is_active"]) == 1),
                "total_games": len(finished),
                "win_rate": round((wins / len(finished)) if finished else 0.0, 4),
                "active_words": sum(1 for w in words if int(w["is_active"]) == 1),
            },
        }
    finally:
        conn.close()
