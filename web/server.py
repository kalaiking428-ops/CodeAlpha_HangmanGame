"""FastAPI server providing Auth, User Hangman Arena, Leaderboard, and Admin Word-Bank."""

from __future__ import annotations

import csv
import io
import json
import random
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from src.game import MAX_WRONG_GUESSES, compute_score, evaluate_guess, mask_word
from web.auth import (
    SESSION_COOKIE_NAME,
    SESSION_MAX_AGE_SECONDS,
    create_session_token,
    get_optional_user,
    require_admin,
    require_user,
)
from web.db import (
    authenticate_user,
    create_user,
    get_active_words,
    get_admin_snapshot,
    get_connection,
    get_leaderboard,
    get_user_games,
    init_db,
    log_audit,
    utc_now,
)

WEB_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(WEB_DIR / "templates"))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="WordGuard AI — Hangman Arena", version="2.0.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(WEB_DIR / "static")), name="static")


class LoginPayload(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)


class RegisterPayload(BaseModel):
    username: str = Field(..., min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_.-]+$")
    full_name: str = Field(..., min_length=2, max_length=80)
    email: str = Field(..., min_length=5, max_length=120)
    password: str = Field(..., min_length=6, max_length=128)


class NewGamePayload(BaseModel):
    pack: str = Field(default="all", pattern=r"^(classic|all)$")


class GuessPayload(BaseModel):
    game_id: int
    letter: str = Field(..., min_length=1, max_length=1)


class WordCreatePayload(BaseModel):
    word: str = Field(..., min_length=3, max_length=24, pattern=r"^[A-Za-z]+$")
    category: str = Field(..., min_length=2, max_length=40)
    hint: str = Field(..., min_length=3, max_length=120)
    pack: str = Field(default="extended", pattern=r"^(classic|extended)$")


class AdminCreateUserPayload(RegisterPayload):
    role: str = Field(default="user", pattern=r"^(user|admin)$")


class AdminUpdateUserPayload(BaseModel):
    role: str | None = Field(default=None, pattern=r"^(user|admin)$")
    is_active: bool | None = None


def _set_auth_cookie(response: Response, user: dict) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=create_session_token(user),
        httponly=True,
        samesite="lax",
        max_age=SESSION_MAX_AGE_SECONDS,
        path="/",
    )


def _format_game_for_client(row: dict) -> dict:
    guessed = json.loads(row["guessed_json"])
    status_val = row["status"]
    return {
        "game_id": row["id"],
        "category": row["category"],
        "pack": row["pack"],
        "word_length": len(row["secret_word"]),
        "masked_word": mask_word(row["secret_word"], guessed),
        "guessed_letters": guessed,
        "wrong_guesses": row["wrong_guesses"],
        "max_wrong": MAX_WRONG_GUESSES,
        "used_hint": bool(row["used_hint"]),
        "hint": row["hint"] if (row["used_hint"] or status_val != "playing") else None,
        "status": status_val,
        "score": row["score"],
        "revealed_word": row["secret_word"].upper() if status_val != "playing" else None,
    }


@app.get("/", response_class=HTMLResponse)
def index_page(request: Request):
    user = get_optional_user(request)
    dest = ("/admin" if user["role"] == "admin" else "/dashboard") if user else "/login"
    return RedirectResponse(url=dest, status_code=status.HTTP_302_FOUND)


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    user = get_optional_user(request)
    if user:
        return RedirectResponse(
            url="/admin" if user["role"] == "admin" else "/dashboard",
            status_code=status.HTTP_302_FOUND,
        )
    return templates.TemplateResponse(request=request, name="login.html", context={})


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(request: Request):
    user = get_optional_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    return templates.TemplateResponse(request=request, name="dashboard.html", context={"user": user})


@app.get("/admin", response_class=HTMLResponse)
def admin_page(request: Request):
    user = get_optional_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    if user["role"] != "admin":
        return RedirectResponse(url="/dashboard", status_code=status.HTTP_302_FOUND)
    return templates.TemplateResponse(request=request, name="admin.html", context={"user": user})


@app.get("/api/health")
def api_health():
    return {"status": "ok", "max_wrong_guesses": MAX_WRONG_GUESSES}


@app.post("/api/auth/login")
def api_login(payload: LoginPayload):
    user = authenticate_user(payload.username, payload.password)
    if not user:
        log_audit(payload.username, "LOGIN_FAILED", "Invalid credentials or disabled account.")
        raise HTTPException(status_code=401, detail="Invalid username or password.")
    log_audit(user["username"], "LOGIN_SUCCESS", f"Signed in as '{user['role']}'.")
    resp = JSONResponse({"user": user, "redirect_to": "/admin" if user["role"] == "admin" else "/dashboard"})
    _set_auth_cookie(resp, user)
    return resp


@app.post("/api/auth/register", status_code=201)
def api_register(payload: RegisterPayload):
    try:
        user = create_user(payload.username, payload.full_name, payload.email, payload.password, role="user")
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Username is already taken.")
    log_audit(user["username"], "USER_REGISTERED", "Created player account.")
    resp = JSONResponse({"user": user, "redirect_to": "/dashboard"}, status_code=201)
    _set_auth_cookie(resp, user)
    return resp


@app.post("/api/auth/logout")
def api_logout(request: Request):
    user = get_optional_user(request)
    if user:
        log_audit(user["username"], "LOGOUT", "User signed out.")
    resp = JSONResponse({"ok": True, "redirect_to": "/login"})
    resp.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return resp


@app.post("/api/game/new")
def api_new_game(payload: NewGamePayload, user: dict = Depends(require_user)):
    words = get_active_words(payload.pack)
    if not words:
        raise HTTPException(status_code=400, detail="No active words available in selected pack.")
    chosen = random.choice(words)

    conn = get_connection()
    try:
        cur = conn.execute(
            """
            INSERT INTO games (user_id, username, secret_word, category, hint, pack, guessed_json, wrong_guesses, used_hint, status, score, created_at)
            VALUES (?, ?, ?, ?, ?, ?, '[]', 0, 0, 'playing', 0, ?)
            """,
            (int(user["id"]), user["username"], chosen["word"], chosen["category"], chosen["hint"], chosen["pack"], utc_now()),
        )
        conn.commit()
        row = dict(conn.execute("SELECT * FROM games WHERE id = ?", (cur.lastrowid,)).fetchone())
        return _format_game_for_client(row)
    finally:
        conn.close()


@app.post("/api/game/guess")
def api_guess_letter(payload: GuessPayload, user: dict = Depends(require_user)):
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM games WHERE id = ? AND user_id = ?", (payload.game_id, int(user["id"]))).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Game session not found.")
        game = dict(row)
        if game["status"] != "playing":
            return _format_game_for_client(game)

        guessed = json.loads(game["guessed_json"])
        try:
            res = evaluate_guess(game["secret_word"], guessed, int(game["wrong_guesses"]), payload.letter)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        new_status = str(res["status"])
        new_wrong = int(res["wrong_guesses"])
        score = compute_score(game["secret_word"], new_wrong, bool(game["used_hint"]), new_status == "won")
        finished_at = utc_now() if new_status != "playing" else None

        conn.execute(
            "UPDATE games SET guessed_json = ?, wrong_guesses = ?, status = ?, score = ?, finished_at = ? WHERE id = ?",
            (json.dumps(res["guessed_letters"]), new_wrong, new_status, score, finished_at, game["id"]),
        )
        conn.commit()
        updated = dict(conn.execute("SELECT * FROM games WHERE id = ?", (game["id"],)).fetchone())
        out = _format_game_for_client(updated)
        out["last_correct"] = bool(res["correct"])
        return out
    finally:
        conn.close()


@app.post("/api/game/hint/{game_id}")
def api_reveal_hint(game_id: int, user: dict = Depends(require_user)):
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM games WHERE id = ? AND user_id = ?", (game_id, int(user["id"]))).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Game not found.")
        conn.execute("UPDATE games SET used_hint = 1 WHERE id = ?", (game_id,))
        conn.commit()
        updated = dict(conn.execute("SELECT * FROM games WHERE id = ?", (game_id,)).fetchone())
        return _format_game_for_client(updated)
    finally:
        conn.close()


@app.get("/api/history")
def api_history(user: dict = Depends(require_user)):
    return {
        "games": get_user_games(int(user["id"]), limit=50),
        "leaderboard": get_leaderboard(limit=10),
    }


@app.get("/api/admin/overview")
def api_admin_overview(_admin: dict = Depends(require_admin)):
    return get_admin_snapshot()


@app.post("/api/admin/words", status_code=201)
def api_admin_add_word(payload: WordCreatePayload, admin: dict = Depends(require_admin)):
    conn = get_connection()
    try:
        word_clean = payload.word.strip().lower()
        cur = conn.execute(
            "INSERT INTO words (word, category, hint, pack, is_active, created_at) VALUES (?, ?, ?, ?, 1, ?)",
            (word_clean, payload.category.strip(), payload.hint.strip(), payload.pack, utc_now()),
        )
        conn.commit()
        log_audit(admin["username"], "ADMIN_ADD_WORD", f"Added word '{word_clean}' ({payload.pack}).")
        return dict(conn.execute("SELECT * FROM words WHERE id = ?", (cur.lastrowid,)).fetchone())
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Word already exists in word bank.")
    finally:
        conn.close()


@app.delete("/api/admin/words/{word_id}")
def api_admin_delete_word(word_id: int, admin: dict = Depends(require_admin)):
    conn = get_connection()
    try:
        row = conn.execute("SELECT word FROM words WHERE id = ?", (word_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Word not found.")
        conn.execute("DELETE FROM words WHERE id = ?", (word_id,))
        conn.commit()
        log_audit(admin["username"], "ADMIN_DELETE_WORD", f"Removed word '{row['word']}'.")
        return {"deleted": word_id}
    finally:
        conn.close()


@app.post("/api/admin/users", status_code=201)
def api_admin_create_user(payload: AdminCreateUserPayload, admin: dict = Depends(require_admin)):
    try:
        created = create_user(payload.username, payload.full_name, payload.email, payload.password, role=payload.role)
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Username already exists.")
    log_audit(admin["username"], "ADMIN_CREATE_USER", f"Created {payload.role} '{payload.username}'.")
    return {"user": created}


@app.patch("/api/admin/users/{user_id}")
def api_admin_update_user(user_id: int, payload: AdminUpdateUserPayload, admin: dict = Depends(require_admin)):
    if user_id == int(admin["id"]) and (payload.is_active is False or payload.role == "user"):
        raise HTTPException(status_code=400, detail="Cannot deactivate or demote your own admin account.")
    conn = get_connection()
    try:
        row = conn.execute("SELECT id, username, role, is_active FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="User not found.")
        new_role = payload.role if payload.role is not None else row["role"]
        new_active = int(payload.is_active) if payload.is_active is not None else int(row["is_active"])
        conn.execute("UPDATE users SET role = ?, is_active = ? WHERE id = ?", (new_role, new_active, user_id))
        conn.commit()
        log_audit(admin["username"], "ADMIN_UPDATE_USER", f"Updated '{row['username']}': role={new_role}, active={bool(new_active)}.")
        return {"ok": True}
    finally:
        conn.close()


@app.delete("/api/admin/users/{user_id}")
def api_admin_delete_user(user_id: int, admin: dict = Depends(require_admin)):
    if user_id == int(admin["id"]):
        raise HTTPException(status_code=400, detail="Cannot delete your own admin account.")
    conn = get_connection()
    try:
        row = conn.execute("SELECT username FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="User not found.")
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
        conn.commit()
        log_audit(admin["username"], "ADMIN_DELETE_USER", f"Deleted user '{row['username']}'.")
        return {"deleted": user_id}
    finally:
        conn.close()


@app.get("/api/admin/export-csv")
def api_admin_export_csv(admin: dict = Depends(require_admin)):
    snapshot = get_admin_snapshot()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["ID", "Player", "Word", "Category", "Pack", "Wrong Guesses", "Hint Used", "Status", "Score", "Created"])
    for g in snapshot["games"]:
        writer.writerow([g["id"], g["username"], g["secret_word"], g["category"], g["pack"], g["wrong_guesses"], bool(g["used_hint"]), g["status"], g["score"], g["created_at"]])
    log_audit(admin["username"], "ADMIN_EXPORT_CSV", "Exported Hangman match CSV.")
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=hangman_matches.csv"})
