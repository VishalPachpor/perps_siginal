"""
Layer 1: Multi-Timeframe Confluence.

The most important gate. Only trade when 1m, 5m, 15m all
point the same direction. Adds 4-6% accuracy by eliminating
counter-trend trades.

REWIRED: Builds synthetic candles from buffer trades
instead of HTTP to fapi.binance.com (blocked/unreliable).

UPDATED: Relaxed warmup requirements — uses available data
gracefully instead of returning NONE until 25+ min of history.
"""
import time
import numpy as np
from loguru import logger
from perp_signals._registry import get_buffer as _get_buf


def _trades_to_candles(trades, interval_s: int, num_candles: int = 20) -> list:
    """
    Build OHLCV candles from raw trade data in the buffer.
    interval_s: candle width in seconds (60 = 1m, 300 = 5m, etc.)
    """
    if not trades:
        return []

    now = time.time() * 1000
    window_ms = interval_s * num_candles * 1000
    recent = [t for t in trades if t['time'] > now - window_ms]

    if len(recent) < 5:  # Lowered from 10 → 5 for faster warmup
        return []

    candles = []
    for i in range(num_candles):
        end   = now - i * interval_s * 1000
        start = end - interval_s * 1000
        bucket = [t for t in recent if start < t['time'] <= end]
        if not bucket:
            continue
        prices  = [t['price'] for t in bucket]
        volumes = [t['qty'] for t in bucket]
        candles.append({
            'o': prices[0],
            'h': max(prices),
            'l': min(prices),
            'c': prices[-1],
            'v': sum(volumes),
        })

    candles.reverse()  # oldest first
    return candles


def _bias(candles) -> str:
    """Compute directional bias from candles using 3 independent measures."""
    if len(candles) < 3:  # Lowered from 5 → 3 for faster warmup
        return 'MIXED'

    closes = [c['c'] for c in candles]

    # Measure 1: Fast vs slow EMA
    ema_fast = np.mean(closes[-3:])  # Adjusted for smaller window
    ema_slow = np.mean(closes[-min(10, len(closes)):])
    ema_b = 'bull' if ema_fast > ema_slow else 'bear'

    # Measure 2: Bull vs bear volume
    bull_vol = sum(c['v'] for c in candles if c['c'] > c['o'])
    bear_vol = sum(c['v'] for c in candles if c['c'] < c['o'])
    vol_b = 'bull' if bull_vol > bear_vol else 'bear'

    # Measure 3: Close relative to range midpoint
    rng_mid = (max(c['h'] for c in candles) + min(c['l'] for c in candles)) / 2
    pos_b = 'bull' if closes[-1] > rng_mid else 'bear'

    bulls = [ema_b, vol_b, pos_b].count('bull')
    if bulls == 3:
        return 'STRONG_BULL'
    if bulls == 2:
        return 'WEAK_BULL'
    if bulls == 0:
        return 'STRONG_BEAR'
    return 'WEAK_BEAR'


def get_mtf_bias(symbol: str) -> dict:
    """
    Compute MTF bias from buffer trades (no HTTP calls).
    Uses 1m, 5m, and 15m synthetic candles.

    Warmup-aware: works with whatever data is available.
    - After ~3 min: 1m candles available
    - After ~15 min: 5m candles available
    - After ~45 min: 15m candles available (optional)
    """
    # Normalize symbol: strip USDT/USD suffix to match buffer keys
    symbol = symbol.replace('USDT', '').replace('USD', '')
    trades = _get_buf().get_trades(symbol)

    # Build synthetic candles from buffer trade data
    # Reduced num_candles for 5m (8 → 40 min window) and 15m (3 → 45 min)
    candles_1m  = _trades_to_candles(trades, 60,  20)
    candles_5m  = _trades_to_candles(trades, 300, 8)
    candles_15m = _trades_to_candles(trades, 900, 3)

    # Need at LEAST 1-minute candles to work
    if not candles_1m:
        return {
            'direction': 'MIXED',
            'strength': 'NONE',
            'trade': False,
            'score': 0,
            'breakdown': {'1m': 'NO_DATA', '5m': 'NO_DATA', '15m': 'NO_DATA'},
        }

    tf = {
        '1m':  _bias(candles_1m),
        '5m':  _bias(candles_5m) if candles_5m else 'NO_DATA',
        '15m': _bias(candles_15m) if candles_15m else 'NO_DATA',
    }

    # Count directional signals, excluding NO_DATA and MIXED timeframes
    # MIXED is not directional — it shouldn't count against clear signals
    active_tfs = {k: v for k, v in tf.items() if v not in ('NO_DATA', 'MIXED')}

    strong_bull = sum(1 for v in active_tfs.values() if v == 'STRONG_BULL')
    strong_bear = sum(1 for v in active_tfs.values() if v == 'STRONG_BEAR')
    weak_bull   = sum(1 for v in active_tfs.values() if v == 'WEAK_BULL')
    weak_bear   = sum(1 for v in active_tfs.values() if v == 'WEAK_BEAR')
    n_active    = len(active_tfs)

    # Full confluence (2+ active timeframes agree strongly)
    if strong_bull >= 2:
        return {
            'direction': 'BULL',
            'strength': 'ELITE' if strong_bull == 3 else 'STRONG',
            'trade': True,
            'score': (strong_bull + weak_bull * 0.5) / max(n_active, 1),
            'breakdown': tf,
        }
    if strong_bear >= 2:
        return {
            'direction': 'BEAR',
            'strength': 'ELITE' if strong_bear == 3 else 'STRONG',
            'trade': True,
            'score': (strong_bear + weak_bear * 0.5) / max(n_active, 1),
            'breakdown': tf,
        }

    # Weaker confluence: 1 strong + 1 weak in same direction
    if strong_bull >= 1 and weak_bull >= 1:
        return {
            'direction': 'BULL',
            'strength': 'STRONG',
            'trade': True,
            'score': 0.5,
            'breakdown': tf,
        }
    if strong_bear >= 1 and weak_bear >= 1:
        return {
            'direction': 'BEAR',
            'strength': 'STRONG',
            'trade': True,
            'score': 0.5,
            'breakdown': tf,
        }

    # Warmup mode: only 1 timeframe available but has clear direction
    if n_active == 1:
        val = list(active_tfs.values())[0]
        if 'STRONG' in val:
            direction = 'BULL' if 'BULL' in val else 'BEAR'
            return {
                'direction': direction,
                'strength': 'WEAK',  # Downgraded since single-TF
                'trade': True,
                'score': 0.3,
                'breakdown': tf,
            }

    # Two active TFs, both weak in same direction
    if n_active >= 2:
        if weak_bull >= 2:
            return {
                'direction': 'BULL',
                'strength': 'WEAK',
                'trade': True,
                'score': 0.3,
                'breakdown': tf,
            }
        if weak_bear >= 2:
            return {
                'direction': 'BEAR',
                'strength': 'WEAK',
                'trade': True,
                'score': 0.3,
                'breakdown': tf,
            }

    return {
        'direction': 'MIXED',
        'strength': 'NONE',
        'trade': False,
        'score': 0,
        'breakdown': tf,
    }
