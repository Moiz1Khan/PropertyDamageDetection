"""Shared password rules for signup, admin, and reset flows."""

from __future__ import annotations

import re

MIN_LENGTH = 8
_MSG = (
    f"Password must be at least {MIN_LENGTH} characters and include "
    "uppercase, lowercase, a number, and a special character."
)


def validate_password(password: str) -> None:
    if len(password) < MIN_LENGTH:
        raise ValueError(_MSG)
    if not re.search(r"[A-Z]", password):
        raise ValueError(_MSG)
    if not re.search(r"[a-z]", password):
        raise ValueError(_MSG)
    if not re.search(r"\d", password):
        raise ValueError(_MSG)
    if not re.search(r"[^A-Za-z0-9]", password):
        raise ValueError(_MSG)