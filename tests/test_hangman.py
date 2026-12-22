"""Unit and FastAPI integration tests for CodeAlpha Python Task 1: Hangman Game."""

from fastapi.testclient import TestClient

from src.game import CLASSIC_WORDS, evaluate_guess, mask_word
from web.server import app


def test_hangman_core_logic() -> None:
    assert len(CLASSIC_WORDS) == 5
    assert mask_word("python", ["p", "n"]) == "P _ _ _ _ N"

    state = evaluate_guess("alpha", [], 0, "a")
    assert state["correct"] is True
    assert state["wrong_guesses"] == 0
    assert state["masked_word"] == "A _ _ _ A"

    miss = evaluate_guess("alpha", ["a"], 0, "z")
    assert miss["correct"] is False
    assert miss["wrong_guesses"] == 1


def test_webapp_user_and_admin_flows(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HANGMAN_DB_PATH", str(tmp_path / "test_hangman.db"))
    monkeypatch.setenv("HANGMAN_SECRET_KEY", "test-hangman-secret")

    with TestClient(app) as client:
        assert client.get("/api/history").status_code == 401
        assert client.get("/api/admin/overview").status_code == 401

        assert client.post("/api/auth/login", json={"username": "user", "password": "User@123"}).status_code == 200
        assert client.get("/api/admin/overview").status_code == 403

        game = client.post("/api/game/new", json={"pack": "classic"}).json()
        assert game["status"] == "playing"
        guess_res = client.post("/api/game/guess", json={"game_id": game["game_id"], "letter": "a"})
        assert guess_res.status_code == 200

        client.post("/api/auth/logout")
        assert client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"}).status_code == 200
        overview = client.get("/api/admin/overview")
        assert overview.status_code == 200
        assert overview.json()["stats"]["active_words"] >= 12
