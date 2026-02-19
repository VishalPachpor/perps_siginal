"""
Layer 6: Cumulative Volume Delta (CVD) Divergence.

Detects divergence between price direction and net buying/selling pressure.
If price is rising but CVD is falling → sellers are absorbing buys → bearish signal.
If price is falling but CVD is rising → buyers are absorbing sells → bullish signal.

Adds +1 to score when divergence is detected.
"""
import numpy as np
from loguru import logger


def compute_cvd(trades: list, window_seconds: int = 900) -> dict:
    """
    Compute CVD from raw trade data.
    
    Args:
        trades: list of trade dicts with 'price', 'qty', 'side', 'time' keys
        window_seconds: lookback window in seconds
    
    Returns:
        dict with 'cvd', 'divergence', 'interpretation' keys
    """
    if len(trades) < 30:
        return {
            "cvd": 0.0,
            "divergence": False,
            "interpretation": "insufficient_data",
        }
    
    import time
    now = time.time() * 1000  # ms
    recent = [t for t in trades if t['time'] > now - window_seconds * 1000]
    
    if len(recent) < 20:
        return {
            "cvd": 0.0,
            "divergence": False,
            "interpretation": "insufficient_data",
        }
    
    # Split into halves for comparison
    mid = len(recent) // 2
    first_half = recent[:mid]
    second_half = recent[mid:]
    
    def _cvd(chunk):
        """Sum of (signed volume). Buy = positive, sell = negative."""
        total = 0.0
        for t in chunk:
            qty = t.get('qty', 0)
            # Binance aggTrade: 'side' or 'isBuyerMaker'
            if t.get('side') == 'buy' or not t.get('isBuyerMaker', True):
                total += qty
            else:
                total -= qty
        return total
    
    cvd_first  = _cvd(first_half)
    cvd_second = _cvd(second_half)
    cvd_total  = cvd_first + cvd_second
    
    # Price change
    price_first  = np.mean([t['price'] for t in first_half])
    price_second = np.mean([t['price'] for t in second_half])
    price_change = (price_second - price_first) / price_first
    
    # CVD change
    cvd_change = cvd_second - cvd_first
    
    # Divergence detection
    divergence = False
    interpretation = "neutral"
    
    # Price up but CVD down → hidden selling → bearish divergence
    if price_change > 0.0003 and cvd_change < -abs(cvd_first) * 0.3:
        divergence = True
        interpretation = "bearish_divergence"
    
    # Price down but CVD up → hidden buying → bullish divergence
    elif price_change < -0.0003 and cvd_change > abs(cvd_first) * 0.3:
        divergence = True
        interpretation = "bullish_divergence"
    
    # Strong one-directional flow (confirms trend)
    elif abs(cvd_total) > 0 and np.sign(cvd_total) == np.sign(price_change):
        interpretation = "trend_confirmation"
    
    return {
        "cvd": round(cvd_total, 4),
        "cvd_change": round(cvd_change, 4),
        "price_change": round(price_change, 6),
        "divergence": divergence,
        "interpretation": interpretation,
    }
