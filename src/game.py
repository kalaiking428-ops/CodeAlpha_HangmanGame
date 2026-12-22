"""Core Hangman game logic (5 predefined classic words + full word-bank support)."""

from __future__ import annotations

import random

CLASSIC_WORDS = ["python", "coding", "alpha", "intern", "logic"]
MAX_WRONG_GUESSES = 6


def mask_word(secret_word: str, guessed_letters: list[str] | set[str]) -> str:
    """Return space-separated masked word with guessed letters revealed."""
    guessed = {ch.lower() for ch in guessed_letters}
    return " ".join(ch.upper() if ch.lower() in guessed else "_" for ch in secret_word)


def evaluate_guess(
    secret_word: str,
    guessed_letters: list[str],
    wrong_guesses: int,
    letter: str,
    max_wrong: int = MAX_WRONG_GUESSES,
) -> dict[str, object]:
    """Process a single letter guess and return updated game state."""
    ch = letter.strip().lower()
    if len(ch) != 1 or not ch.isalpha():
        raise ValueError("Please provide a single alphabetic letter (A-Z).")

    word = secret_word.lower()
    if ch in guessed_letters:
        return {
            "already_guessed": True,
            "correct": ch in word,
            "guessed_letters": guessed_letters,
            "wrong_guesses": wrong_guesses,
            "masked_word": mask_word(word, guessed_letters),
            "status": _compute_status(word, guessed_letters, wrong_guesses, max_wrong),
        }

    updated_guesses = [*guessed_letters, ch]
    is_correct = ch in word
    updated_wrong = wrong_guesses if is_correct else wrong_guesses + 1
    status = _compute_status(word, updated_guesses, updated_wrong, max_wrong)

    return {
        "already_guessed": False,
        "correct": is_correct,
        "guessed_letters": updated_guesses,
        "wrong_guesses": updated_wrong,
        "masked_word": mask_word(word, updated_guesses),
        "status": status,
    }


def _compute_status(word: str, guessed_letters: list[str], wrong_guesses: int, max_wrong: int) -> str:
    if all(ch in guessed_letters for ch in word):
        return "won"
    if wrong_guesses >= max_wrong:
        return "lost"
    return "playing"


def compute_score(word: str, wrong_guesses: int, used_hint: bool, won: bool) -> int:
    if not won:
        return 0
    base = len(set(word)) * 20
    bonus = (MAX_WRONG_GUESSES - wrong_guesses) * 15
    penalty = 20 if used_hint else 0
    return max(10, base + bonus - penalty)


def pick_random_word(words: list[str] | None = None) -> str:
    pool = words or CLASSIC_WORDS
    return random.choice(pool).lower()
