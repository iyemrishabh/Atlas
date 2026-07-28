"""Compatibility helper for StrEnum (added in Python 3.11)."""

from __future__ import annotations

import sys
from enum import Enum

if sys.version_info >= (3, 11):  # noqa: UP036
    from enum import StrEnum
else:

    class StrEnum(str, Enum):  # noqa: UP042
        """Fallback StrEnum implementation for Python < 3.11."""

        def __str__(self) -> str:
            return str(self.value)

__all__ = ["StrEnum"]
