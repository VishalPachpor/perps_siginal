"""
Layer 5: Microstructure Analysis (Phase 4 Upgrade)

Replaces RSI with institutional-grade signals:
  1. VWAP Z-Score — price deviation from volume-weighted average
  2. Volume Profile (LVN/HVN) — retained from layer5_vp.py
  3. Liquidity Sweep Detection — detects stop hunts / fake breakouts

VWAP Z-Score Logic:
  - Z > +2.0: Price extended above VWAP → mean reversion SHORT signal
  - Z < -2.0: Price extended below VWAP → mean reversion LONG signal
  - |Z| < 0.5: Price near VWAP → neutral / no signal
"""
import time
import numpy as np
from loguru import logger

from perp_signals.constants import VP_TICK
from perp_signals._registry import get_buffer as _get_buf


# ── VWAP Calculation ────────────────────────────────────────────────
def calculate_vwap(trades: list, window_seconds: int = 900) -> dict:
    """
    Calculate VWAP and Z-Score from raw trade data.
    
    Returns:
        vwap: float — volume-weighted average price
        z_score: float — (current_price - vwap) / std_dev
        signal: str — 'LONG_REVERSION' | 'SHORT_REVERSION' | 'NEUTRAL'
        active: bool — whether signal is actionable
    """
    if not trades:
        return {'vwap': 0.0, 'z_score': 0.0, 'signal': 'NEUTRAL', 'active': False}

    now_ms = time.time() * 1000
    cutoff_ms = now_ms - (window_seconds * 1000)
    recent = [t for t in trades if t.get('time', 0) > cutoff_ms]

    if len(recent) < 20:
        return {'vwap': 0.0, 'z_score': 0.0, 'signal': 'NEUTRAL', 'active': False}

    prices = np.array([t['price'] for t in recent], dtype=float)
    volumes = np.array([t.get('qty', t.get('amount', 1.0)) for t in recent], dtype=float)

    # VWAP = sum(price * volume) / sum(volume)
    total_vol = volumes.sum()
    if total_vol == 0:
        return {'vwap': 0.0, 'z_score': 0.0, 'signal': 'NEUTRAL', 'active': False}

    vwap = float(np.dot(prices, volumes) / total_vol)

    # Standard deviation of prices (volume-weighted)
    variance = float(np.dot(volumes, (prices - vwap) ** 2) / total_vol)
    std_dev = float(np.sqrt(variance)) if variance > 0 else 1e-6

    current_price = float(prices[-1])
    z_score = (current_price - vwap) / std_dev

    # Signal classification
    if z_score > 2.0:
        signal = 'SHORT_REVERSION'   # Price too far above VWAP → expect pullback
        active = True
    elif z_score < -2.0:
        signal = 'LONG_REVERSION'    # Price too far below VWAP → expect bounce
        active = True
    elif abs(z_score) < 0.5:
        signal = 'AT_VWAP'           # Price at VWAP → no directional bias
        active = False
    else:
        signal = 'NEUTRAL'
        active = False

    return {
        'vwap': round(vwap, 6),
        'z_score': round(z_score, 3),
        'signal': signal,
        'active': active,
        'std_dev': round(std_dev, 6),
        'current_price': current_price,
        'n_trades': len(recent),
    }


# ── Volume Profile (retained from layer5_vp.py) ─────────────────────
def compute_volume_profile(symbol: str, lookback_minutes: int = 60) -> dict:
    """
    Compute Volume Profile: LVN/HVN detection and Point of Control.
    Retained from original layer5_vp.py for backward compatibility.
    """
    trades = _get_buf().get_trades(symbol)

    now = time.time() * 1000
    window_ms = lookback_minutes * 60 * 1000
    recent = [t for t in trades if t['time'] > now - window_ms]

    if len(recent) < 50:
        return {'in_lvn': False, 'poc': 0, 'profile': {}}

    # Robust handling for VP_TICK (dict vs float)
    if isinstance(VP_TICK, dict):
        tick_size = VP_TICK.get('ETH', 0.01)
    else:
        tick_size = float(VP_TICK)
    if 'BTC' in symbol:
        tick_size = 0.001

    volume_profile = {}
    for t in recent:
        price = t['price']
        vol = t.get('qty', t.get('amount', 0))
        bucket = round(price / tick_size) * tick_size
        volume_profile[bucket] = volume_profile.get(bucket, 0) + vol

    if not volume_profile:
        return {'in_lvn': False, 'poc': 0, 'profile': {}}

    sorted_levels = sorted(volume_profile.items(), key=lambda x: x[1], reverse=True)
    poc = sorted_levels[0][0]

    current_price = recent[-1]['price']
    current_bucket = round(current_price / tick_size) * tick_size
    current_vol = volume_profile.get(current_bucket, 0)
    poc_vol = sorted_levels[0][1]
    in_lvn = current_vol < (poc_vol * 0.3)

    return {
        'in_lvn': in_lvn,
        'poc': poc,
        'profile': volume_profile,
        'current_vol': current_vol,
        'poc_vol': poc_vol,
    }


# ── Liquidity Sweep Detection ────────────────────────────────────────
def detect_liquidity_sweep(symbol: str, lookback_seconds: int = 60) -> dict:
    """
    Detect liquidity sweeps (stop hunts) — rapid price spike then reversal.
    
    Pattern: Price moves >1.5 std_dev in <30s then reverses >50% of the move.
    This is a high-probability reversal signal used by institutional traders.
    """
    trades = _get_buf().get_trades(symbol)
    if not trades or len(trades) < 30:
        return {'sweep_detected': False, 'direction': 'none'}

    now_ms = time.time() * 1000
    cutoff_ms = now_ms - (lookback_seconds * 1000)
    recent = [t for t in trades if t.get('time', 0) > cutoff_ms]

    if len(recent) < 10:
        return {'sweep_detected': False, 'direction': 'none'}

    prices = [t['price'] for t in recent]
    std_dev = float(np.std(prices)) if len(prices) > 2 else 0
    if std_dev < 1e-6:
        return {'sweep_detected': False, 'direction': 'none'}

    # Find peak and trough
    high = max(prices)
    low = min(prices)
    current = prices[-1]
    move_range = high - low

    # Sweep up then reversal
    if move_range > 1.5 * std_dev:
        high_idx = prices.index(high)
        low_idx = prices.index(low)

        # Sweep high then reverse down
        if high_idx < len(prices) - 3 and current < high - 0.5 * move_range:
            return {'sweep_detected': True, 'direction': 'down', 'magnitude': round(move_range, 4)}

        # Sweep low then reverse up
        if low_idx < len(prices) - 3 and current > low + 0.5 * move_range:
            return {'sweep_detected': True, 'direction': 'up', 'magnitude': round(move_range, 4)}

    return {'sweep_detected': False, 'direction': 'none'}


# ── Combined Microstructure Signal ──────────────────────────────────
def get_microstructure_signals(symbol: str) -> dict:
    """
    Combine all microstructure signals into a single dict.
    Called by aggregator.py instead of compute_volume_profile.
    """
    trades = _get_buf().get_trades(symbol)

    vwap_data = calculate_vwap(list(trades), window_seconds=900)
    vp_data = compute_volume_profile(symbol)
    sweep_data = detect_liquidity_sweep(symbol)

    return {
        # VWAP
        'vwap': vwap_data['vwap'],
        'vwap_z_score': vwap_data['z_score'],
        'vwap_signal': vwap_data['signal'],
        'vwap_active': vwap_data['active'],
        # Volume Profile (backward compat)
        'in_lvn': vp_data['in_lvn'],
        'poc': vp_data['poc'],
        # Liquidity Sweep
        'sweep_detected': sweep_data['sweep_detected'],
        'sweep_direction': sweep_data.get('direction', 'none'),
    }
