"""Classic Console Hangman Game (CodeAlpha Python Task 1 Simplified Scope)."""

import random

WORDS = ["python", "coding", "alpha", "intern", "logic"]
MAX_INCORRECT = 6


def play_console_hangman() -> None:
    secret = random.choice(WORDS)
    guessed: list[str] = []
    incorrect = 0

    print("=== Welcome to CodeAlpha Hangman ===")
    print(f"Guess the {len(secret)}-letter word! Max incorrect guesses: {MAX_INCORRECT}\n")

    while incorrect < MAX_INCORRECT:
        display = " ".join(ch if ch in guessed else "_" for ch in secret)
        print(f"Word: {display}   |   Incorrect guesses: {incorrect}/{MAX_INCORRECT}")

        if "_" not in display:
            print(f"\nCongratulations! You guessed the word '{secret.upper()}'!")
            return

        guess = input("Enter a letter: ").strip().lower()
        if len(guess) != 1 or not guess.isalpha():
            print("Invalid input. Enter a single letter A-Z.\n")
            continue

        if guess in guessed:
            print(f"You already guessed '{guess}'. Try another letter.\n")
            continue

        guessed.append(guess)
        if guess in secret:
            print(f"Good job! '{guess}' is in the word.\n")
        else:
            incorrect += 1
            print(f"Wrong! '{guess}' is not in the word.\n")

    print(f"Game Over! The word was '{secret.upper()}'.")


if __name__ == "__main__":
    play_console_hangman()
