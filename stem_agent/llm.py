"""Shared helpers for OpenAI chat completions (e.g. reproducibility seed)."""

from __future__ import annotations

import os
from typing import Any


def chat_model() -> str:
    """Chat model id (default ``gpt-4o``). Set ``STEM_CHAT_MODEL`` for local / other providers."""
    return os.environ.get("STEM_CHAT_MODEL", "gpt-4o")


def chat_completion_kwargs(seed: int | None) -> dict[str, Any]:
    if seed is None:
        return {}
    return {"seed": seed}
