"""
Layer 2: Order Flow + Book Pressure.

15-min system uses 2-minute OFI window (vs 30s for 5-min system).
Longer window = less noise, more reliable signal.
"""
import time

import numpy as np

from perp_signals._registry import get_buffer as _get_buf


def compute_ofi(trades, window_seconds: int = 120) -> float:
    """
    Order Flow Imbalance over a time window.
    Returns [-1, 1] where positive = buy pressure.
    """
    now = time.time() * 1000
    recent = [t for t in trades if t['time'] > now - window_seconds * 1000]
    if len(recent) < 10:
        return 0.0
    buy_v  = sum(t['qty'] for t in recent if not t.get('is_maker', False))
    sell_v = sum(t['qty'] for t in recent if t.get('is_maker', False))
    total  = buy_v + sell_v
    return round((buy_v - sell_v) / total, 4) if total > 0 else 0.0


def compute_ofi_acceleration(trades) -> float:
    """Rate of change of OFI — is buying pressure growing or dying?"""
    short = compute_ofi(trades, 30)
    long_ = compute_ofi(trades, 120)
    return round(short - long_, 4)


def book_imbalance(bids, asks, depth: int = 10) -> float:
    """
    Exponentially-weighted book imbalance.
    Closer levels count more.
    """
    if not bids or not asks:
        return 0.0
    weights = np.exp(-np.arange(depth) * 0.3)
    bid_p = sum(
        bids[i][1] * weights[i] for i in range(min(len(bids), depth))
    )
    ask_p = sum(
        asks[i][1] * weights[i] for i in range(min(len(asks), depth))
    )
    total = bid_p + ask_p
    return round((bid_p - ask_p) / total, 4) if total > 0 else 0.0


def get_orderflow_signals(symbol: str = 'ETH') -> dict:
    """
    Composite order flow signal combining OFI (60%) and book (40%).
    """
    trades = _get_buf().get_trades(symbol)
    bids, asks = _get_buf().get_depth(symbol)

    ofi      = compute_ofi(trades, 120)
    ofi_acc  = compute_ofi_acceleration(trades)
    book     = book_imbalance(bids, asks, 10)

    # Composite score: OFI dominates (60%), book confirms (40%)
    composite = ofi * 0.6 + book * 0.4

    return {
        'ofi': ofi,
        'ofi_accel': ofi_acc,
        'book_imbalance': book,
        'composite': round(composite, 4),
        'direction': (
            'bull' if composite > 0.15
            else 'bear' if composite < -0.15
            else 'neutral'
        ),
        'strong': abs(composite) > 0.20, # Relaxed from 0.35 for Phase 5 Calibration
    }
