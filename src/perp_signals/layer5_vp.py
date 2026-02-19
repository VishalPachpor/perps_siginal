"""
Layer 5: Volume Profile Analysis
- Identifies if price is inside a Low Volume Node (LVN)
- Computes Value Area High/Low (VAH/VAL) and Point of Control (POC)
"""
import time
import numpy as np

from perp_signals.constants import VP_TICK
from perp_signals._registry import get_buffer as _get_buf


def compute_volume_profile(symbol: str, lookback_minutes: int = 60) -> dict:
    # Use centralized buffer access
    trades = _get_buf().get_trades(symbol)
    
    now = time.time() * 1000
    window_ms = lookback_minutes * 60 * 1000

    recent = [t for t in trades if t['time'] > now - window_ms]

    if len(recent) < 50:
        return {'in_lvn': False, 'poc': 0, 'profile': {}}

    # Adjust tick size based on asset?
    # For now use config
    # Robust handling for VP_TICK (dict vs float)
    if isinstance(VP_TICK, dict):
        tick_size = VP_TICK.get(symbol, VP_TICK.get('ETH', 0.01))
    else:
        tick_size = float(VP_TICK)
    if 'BTC' in symbol: tick_size = VP_TICK.get('BTC', 1.0) if isinstance(VP_TICK, dict) else 0.001
    # Actually binary options are 0.0-1.0. Tick 0.01 is fine.
    
    volume_profile = {}
    
    for t in recent:
        price = t['price']
        vol = t.get('qty', t.get('amount', 0))
        
        # Bucket
        bucket = round(price / tick_size) * tick_size
        volume_profile[bucket] = volume_profile.get(bucket, 0) + vol

    if not volume_profile:
        return {'in_lvn': False, 'poc': 0, 'profile': {}}

    # Sort regular profile
    sorted_levels = sorted(volume_profile.items(), key=lambda x: x[1], reverse=True)
    poc = sorted_levels[0][0]
    
    # Check if current price is in LVN
    # LVN defined as < 20% of POC volume?
    current_price = recent[-1]['price']
    current_bucket = round(current_price / tick_size) * tick_size
    current_vol = volume_profile.get(current_bucket, 0)
    
    poc_vol = sorted_levels[0][1]
    in_lvn = current_vol < (poc_vol * 0.3)  # 30% threshold

    return {
        'in_lvn': in_lvn,
        'poc': poc,
        'profile': volume_profile,
        'current_vol': current_vol,
        'poc_vol': poc_vol
    }
