"""Vercel FastAPI entrypoint forwarding to app.main.app."""

from app.main import app

__all__ = ["app"]
