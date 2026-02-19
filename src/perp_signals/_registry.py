"""
Buffer Registry — lets each bot inject its own buffer at startup.

Because the two bots have different buffer implementations (different
field names, different data shapes), we use a simple module-level
variable + setter that each bot calls once at startup.

Usage (in each bot's main.py, before importing any signal layers):
  from perp_signals._registry import set_buffer
  from data.buffer import buffer           # your bot's buffer
  set_buffer(buffer)
"""
from __future__ import annotations
from typing import Any, Optional

_buffer: Optional[Any] = None


def set_buffer(buf: Any):
    """
    Register the active buffer with the signal package.
    Call once at startup before any signal layer is used.
    """
    global _buffer
    _buffer = buf


def get_buffer() -> Any:
    """Return the currently registered buffer. Raises if not set."""
    if _buffer is None:
        raise RuntimeError(
            "perp_signals: no buffer registered. "
            "Call perp_signals.set_buffer(your_buffer) before importing signal layers."
        )
    return _buffer
