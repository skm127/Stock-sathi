"""Data path resolver supporting both monorepo root and isolated backend deployments."""

from __future__ import annotations

from pathlib import Path

from app.config import BACKEND_DIR, REPO_ROOT


def resolve_data_file(*parts: str) -> Path:
    """Return data path from repo root data/ or fallback to backend/bundled_data/."""
    repo_candidate = REPO_ROOT / "data" / Path(*parts)
    if repo_candidate.exists():
        return repo_candidate
    bundled_candidate = BACKEND_DIR / "bundled_data" / Path(*parts)
    if bundled_candidate.exists():
        return bundled_candidate
    return repo_candidate
