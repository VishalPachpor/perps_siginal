"""
Buffer Protocol — abstract interface the signal layers depend on.

Both the Polymarket bot buffer and the perps bot buffer satisfy this protocol
(duck typing — no literal inheritance required).

Signal layers call:
  _get_buf().get_trades(symbol)         → deque[dict]
  buffer.get_book_snapshots(symbol) → deque[dict]
  buffer.get_mark_price(symbol)     → float   (perps) / last_price (Polymarket)
  _get_buf().get_funding(symbol)        → { rate, next_time }
"""
from typing import Protocol, runtime_checkable
from collections import deque


@runtime_checkable
class BufferProtocol(Protocol):
    """Any object satisfying this interface can be injected into signal layers."""

    def get_trades(self, symbol: str) -> deque:
        ...

    def get_book_snapshots(self, symbol: str) -> deque:
        ...

    def get_depth(self, symbol: str) -> tuple[list, list]:
        ...

    def get_mark_price(self, symbol: str) -> float:
        ...

    def get_funding(self, symbol: str) -> dict:
        ...
