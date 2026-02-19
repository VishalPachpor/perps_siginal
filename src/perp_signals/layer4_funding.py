"""
Layer 4: Funding Rate Extreme Detector.

Extreme funding = crowded trade = contrarian signal.
Historical accuracy of extreme funding reversals: 69-73%.

REWIRED: Uses Bybit funding rate from buffer
instead of HTTP to fapi.binance.com (blocked/unreliable).
"""
from perp_signals._registry import get_buffer as _get_buf


def get_funding_signal(symbol: str) -> dict:
    """
    Positive funding > 0.05% = too many longs = bearish fade.
    Negative funding < -0.03% = too many shorts = bullish fade.

    Data source: Bybit WebSocket funding rate stored in buffer.
    """
    # Get funding rate from buffer (populated by bybit_ws.py)
    # get_funding() returns dict {'rate': float, 'next_time': int} per BufferProtocol
    fr_data = _get_buf().get_funding(symbol)
    fr = fr_data.get('rate', 0.0) if isinstance(fr_data, dict) else float(fr_data)

    # If no funding data yet, return neutral
    if fr == 0.0:
        return {
            'signal': 'NO_DATA', 'fr': 0, 'avg': 0,
            'direction': 'neutral', 'strength': 'NONE',
            'active': False, 'trend': 'unknown',
        }

    # Can't compute rolling average from buffer alone — use current vs zero
    avg_fr = 0  # Baseline: neutral funding

    fr_trend = 'elevated' if abs(fr) > 0.0002 else 'normal'

    if fr > 0.0005:        # 0.05% — extreme longs, fade up
        return {
            'signal': 'EXTREME_LONG_CROWD', 'fr': fr, 'avg': avg_fr,
            'direction': 'bearish', 'strength': 'HIGH',
            'active': True, 'trend': fr_trend,
        }
    elif fr > 0.0002:
        return {
            'signal': 'ELEVATED_LONGS', 'fr': fr, 'avg': avg_fr,
            'direction': 'slight_bearish', 'strength': 'LOW',
            'active': False, 'trend': fr_trend,
        }
    elif fr < -0.0003:     # -0.03% — extreme shorts, fade down
        return {
            'signal': 'EXTREME_SHORT_CROWD', 'fr': fr, 'avg': avg_fr,
            'direction': 'bullish', 'strength': 'HIGH',
            'active': True, 'trend': fr_trend,
        }
    elif fr < -0.0001:
        return {
            'signal': 'ELEVATED_SHORTS', 'fr': fr, 'avg': avg_fr,
            'direction': 'slight_bullish', 'strength': 'LOW',
            'active': False, 'trend': fr_trend,
        }
    return {
        'signal': 'NEUTRAL', 'fr': fr, 'avg': avg_fr,
        'direction': 'neutral', 'strength': 'NONE',
        'active': False, 'trend': fr_trend,
    }
