"""
Layer 3: BTC Correlation Filter.

ETH/SOL-specific edge. When ETH/SOL diverges from BTC
(lags or leads), a snap-back is likely. This signal does not
exist in the 5-min BTC system.
"""
import time

from perp_signals.constants import BETA
from perp_signals._registry import get_buffer as _get_buf


def compute_correlation_signal(symbol: str) -> dict:
    """
    Compare target asset return vs beta-adjusted BTC return.
    Significant divergence predicts snap-back.
    """
    # Normalize symbol: strip venue suffix (e.g. 'ETHUSDT' → 'ETH')
    base_sym = symbol.replace('USDT', '').replace('USD', '')

    now = time.time() * 1000
    window_ms = 15 * 60 * 1000  # 15 minutes

    if 'BTC' in base_sym:
        return {'signal': 'BTC_BASE', 'trade': False, 'divergence': 0}

    # Get returns from trade buffer
    btc_recent = [t for t in _get_buf().get_trades("BTC") if t['time'] > now - window_ms]
    target_trades = _get_buf().get_trades("ETH") if 'ETH' in base_sym else _get_buf().get_trades("SOL")
    tgt_recent = [t for t in target_trades if t['time'] > now - window_ms]

    if len(btc_recent) < 20 or len(tgt_recent) < 20:
        return {'signal': 'NO_DATA', 'trade': False, 'divergence': 0}

    btc_ret = (
        (btc_recent[-1]['price'] - btc_recent[0]['price'])
        / btc_recent[0]['price']
    )
    tgt_ret = (
        (tgt_recent[-1]['price'] - tgt_recent[0]['price'])
        / tgt_recent[0]['price']
    )

    beta = BETA.get(base_sym, 1.0)
    expected = btc_ret * beta
    divergence = tgt_ret - expected

    THRESH = 0.003  # 0.3% divergence = meaningful

    if divergence < -THRESH:
        # Target lagging BTC badly — catchup rally likely
        conf = 'HIGH' if divergence < -0.005 else 'MEDIUM'
        return {
            'signal': 'BULLISH_CATCHUP',
            'divergence': round(divergence, 5),
            'btc_ret': round(btc_ret, 5),
            'target_ret': round(tgt_ret, 5),
            'confidence': conf,
            'trade_direction': 'up',
            'trade': True,
        }

    if divergence > THRESH:
        # Target running ahead of BTC — may correct
        return {
            'signal': 'BEARISH_OVEREXTENSION',
            'divergence': round(divergence, 5),
            'btc_ret': round(btc_ret, 5),
            'target_ret': round(tgt_ret, 5),
            'confidence': 'MEDIUM',
            'trade_direction': 'down',
            'trade': True,
        }

    return {
        'signal': 'NO_DIVERGENCE',
        'divergence': round(divergence, 5),
        'trade': False,
    }
