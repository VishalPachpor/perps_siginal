"""
Setup Detectors — 4 pattern recognizers.

Each returns {'detected': True/False, ...} with trade direction
and confidence level.
"""
import time

import numpy as np

from perp_signals._registry import get_buffer as _get_buf


# ── Setup 1: Liquidity Sweep Reversal ───────────────────────────────
def detect_sweep_reversal(symbol: str = 'ETH') -> dict:
    """
    Detects: price sweeps a recent high/low → reverses.
    Accuracy: 68-72% when confirmed by other layers.
    """
    trades = _get_buf().get_trades(symbol) if hasattr(buffer, 'get_trades') else (_get_buf().get_trades("ETH") if symbol == 'ETH' else _get_buf().get_trades("SOL"))
    now = time.time() * 1000

    last_5m = [t for t in trades if t['time'] > now - 300_000]
    prev_15m = [
        t for t in trades if now - 900_000 < t['time'] <= now - 300_000
    ]

    if len(last_5m) < 20 or len(prev_15m) < 20:
        return {'detected': False}

    prev_high = max(t['price'] for t in prev_15m)
    prev_low  = min(t['price'] for t in prev_15m)

    recent_p  = [t['price'] for t in last_5m]
    cur_close = recent_p[-1]
    cur_high  = max(recent_p)
    cur_low   = min(recent_p)

    # Bullish sweep: swept below low, then recovered
    if cur_low < prev_low and cur_close > prev_low:
        wick = (cur_close - cur_low) / (cur_high - cur_low + 1e-9)
        if wick > 0.55:
            return {
                'detected': True, 'type': 'SWEEP_BULL',
                'direction': 'up', 'trade': 'BUY_YES',
                'wick_ratio': round(wick, 3),
                'confidence': 'HIGH' if wick > 0.70 else 'MEDIUM',
            }

    # Bearish sweep: swept above high, then dropped
    if cur_high > prev_high and cur_close < prev_high:
        wick = (cur_high - cur_close) / (cur_high - cur_low + 1e-9)
        if wick > 0.55:
            return {
                'detected': True, 'type': 'SWEEP_BEAR',
                'direction': 'down', 'trade': 'BUY_NO',
                'wick_ratio': round(wick, 3),
                'confidence': 'HIGH' if wick > 0.70 else 'MEDIUM',
            }

    return {'detected': False}


# ── Setup 2: OFI Divergence ────────────────────────────────────────
def detect_ofi_divergence(
    symbol: str = 'ETH', of_signals: dict | None = None
) -> dict:
    """
    Detects: price flat but order flow extreme = building energy.
    NOTE: This setup's confidence is flagged as OFI-derived
    so the aggregator can avoid double-counting (Fix 3).
    """
    trades = _get_buf().get_trades(symbol) if hasattr(buffer, 'get_trades') else (_get_buf().get_trades("ETH") if symbol == 'ETH' else _get_buf().get_trades("SOL"))
    now = time.time() * 1000

    last_3m = [t for t in trades if t['time'] > now - 180_000]
    if len(last_3m) < 15 or not of_signals:
        return {'detected': False}

    prices = [t['price'] for t in last_3m]
    price_range_pct = (max(prices) - min(prices)) / prices[0]

    price_flat  = price_range_pct < 0.0015   # less than 0.15% range (relaxed from 0.08%)
    ofi_extreme = abs(of_signals['ofi']) > 0.35  # 35%+ one-sided (relaxed from 55%)
    book_absorb = abs(of_signals['book_imbalance']) > 0.20  # relaxed from 0.30
    same_dir    = (of_signals['ofi'] > 0) == (of_signals['book_imbalance'] > 0)

    if price_flat and ofi_extreme and book_absorb and same_dir:
        direction = 'up' if of_signals['ofi'] > 0 else 'down'
        return {
            'detected': True, 'type': 'OFI_DIVERGENCE',
            'direction': direction,
            'trade': 'BUY_YES' if direction == 'up' else 'BUY_NO',
            'ofi': round(of_signals['ofi'], 3),
            'confidence': 'HIGH',
            'ofi_driven': True,  # Fix 3: flag for decorrelation
        }
    return {'detected': False}


# ── Setup 3: VWAP Snap + OFI Confirmation ──────────────────────────
def detect_vwap_snap(
    symbol: str = 'ETH', of_signals: dict | None = None
) -> dict:
    """
    Detects: price far from VWAP + order flow pushing back toward VWAP.
    """
    now = time.time() * 1000
    trades = _get_buf().get_trades(symbol) if hasattr(buffer, 'get_trades') else (_get_buf().get_trades("ETH") if symbol == 'ETH' else _get_buf().get_trades("SOL"))
    session = [t for t in trades if t['time'] > now - 4 * 3600 * 1000]

    if len(session) < 50 or not of_signals:
        return {'detected': False}

    prices  = np.array([t['price'] for t in session])
    volumes = np.array([t['qty'] for t in session])
    vwap = np.sum(prices * volumes) / np.sum(volumes)

    cp  = prices[-1]
    dev = (cp - vwap) / vwap
    THRESH = 0.0018  # 0.18% deviation threshold (wider than BTC)

    # Price far ABOVE vwap + sell flow = snap down
    if dev > THRESH and of_signals['ofi'] < -0.20:  # relaxed from -0.30
        return {
            'detected': True, 'type': 'VWAP_SNAP_DOWN',
            'direction': 'down', 'trade': 'BUY_NO',
            'vwap': round(vwap, 4), 'deviation': f'{dev:.3%}',
            'confidence': 'HIGH' if abs(dev) > 0.003 else 'MEDIUM',
            'ofi_driven': True,  # Fix 3: flag
        }

    # Price far BELOW vwap + buy flow = snap up
    if dev < -THRESH and of_signals['ofi'] > 0.20:  # relaxed from 0.30
        return {
            'detected': True, 'type': 'VWAP_SNAP_UP',
            'direction': 'up', 'trade': 'BUY_YES',
            'vwap': round(vwap, 4), 'deviation': f'{dev:.3%}',
            'confidence': 'HIGH' if abs(dev) > 0.003 else 'MEDIUM',
            'ofi_driven': True,  # Fix 3: flag
        }

    return {'detected': False}


# ── Setup 4: Clean Breakout with Volume Expansion ──────────────────
def detect_clean_breakout(
    symbol: str = 'ETH', of_signals: dict | None = None
) -> dict:
    """
    Detects: price breaks range + volume expansion 1.8x + clean body.
    """
    now = time.time() * 1000
    trades = _get_buf().get_trades(symbol) if hasattr(buffer, 'get_trades') else (_get_buf().get_trades("ETH") if symbol == 'ETH' else _get_buf().get_trades("SOL"))

    last_3m = [t for t in trades if t['time'] > now - 180_000]
    prev_10m = [
        t for t in trades if now - 780_000 < t['time'] <= now - 180_000
    ]

    if len(last_3m) < 20 or len(prev_10m) < 20:
        return {'detected': False}

    prev_high = max(t['price'] for t in prev_10m)
    prev_low  = min(t['price'] for t in prev_10m)
    recent_p  = [t['price'] for t in last_3m]
    cur_close = recent_p[-1]
    cur_high  = max(recent_p)
    cur_low   = min(recent_p)

    vol_recent = sum(t['qty'] for t in last_3m)
    vol_prev   = (
        sum(t['qty'] for t in prev_10m[-len(last_3m):]) if prev_10m else 1
    )
    vol_ratio = vol_recent / (vol_prev + 1e-9)

    if not of_signals or vol_ratio < 1.4:  # relaxed from 1.8
        return {'detected': False}

    # Bullish: closed above prev high, clean (no wick), strong OFI
    if (
        cur_close > prev_high * 1.0007
        and (cur_high - cur_close) / (cur_high - cur_low + 1e-9) < 0.25
        and of_signals['ofi'] > 0.40
    ):
        return {
            'detected': True, 'type': 'BULL_BREAKOUT',
            'direction': 'up', 'trade': 'BUY_YES',
            'vol_ratio': round(vol_ratio, 2),
            'confidence': 'HIGH' if vol_ratio > 2.5 else 'MEDIUM',
            'ofi_driven': True,  # Fix 3: flag
        }

    # Bearish: closed below prev low, clean, strong sell OFI
    if (
        cur_close < prev_low * 0.9993
        and (cur_close - cur_low) / (cur_high - cur_low + 1e-9) < 0.25
        and of_signals['ofi'] < -0.40
    ):
        return {
            'detected': True, 'type': 'BEAR_BREAKOUT',
            'direction': 'down', 'trade': 'BUY_NO',
            'vol_ratio': round(vol_ratio, 2),
            'confidence': 'HIGH' if vol_ratio > 2.5 else 'MEDIUM',
            'ofi_driven': True,  # Fix 3: flag
        }

    return {'detected': False}
