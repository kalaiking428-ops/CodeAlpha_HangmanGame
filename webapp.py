"""Uvicorn entrypoint for WordGuard AI Hangman Website (port 8003)."""

import os

import uvicorn

if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8003"))
    uvicorn.run("web.server:app", host=host, port=port, reload=False)
