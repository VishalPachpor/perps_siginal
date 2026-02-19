"""
Session Gate — adapts execution during different liquidity regimes.

UTC 22:00 to 07:00 = dead session (low liquidity, high spread).
IST equivalent: 3:30 AM to 12:30 PM.

Dead sessions now use REDUCED sizing (30%) instead of hard block.
This allows ELITE signals (Score ≥ 8) to trade overnight while
protecting capital with smaller positions.

Each session returns:
  - size_multiplier: position sizing scalar
  - trade: whether normal trading is allowed
  - spread_threshold: max acceptable spread for alerts
"""
from datetime import datetime, timezone
from loguru import logger


# (hour_range, size_multiplier, trading_allowed, max_spread)
SESSIONS = {
    'london_open': (range(7, 10),  1.00, True,  0.06),  # Peak liquidity
    'london_core': (range(10, 13), 0.90, True,  0.06),
    'ny_overlap':  (range(13, 16), 1.00, True,  0.06),  # Peak liquidity
    'us_core':     (range(16, 20), 0.85, True,  0.06),
    'us_late':     (range(20, 22), 0.70, True,  0.10),  # Transition
    'dead_1':      (range(22, 24), 0.30, True,  0.15),  # Reduced size, wider spread OK
    'dead_2':      (range(0, 7),   0.30, True,  0.15),  # Reduced size, wider spread OK
}


def get_session() -> dict:
    """
    Returns current session info based on UTC hour.
    
    Returns:
        dict with keys: name, hour_utc, trade, size_mult, spread_threshold
    """
    hour = datetime.now(timezone.utc).hour
    for name, (hrs, mult, trade, max_spread) in SESSIONS.items():
        if hour in hrs:
            if mult < 0.50:
                logger.debug(f"Low-liquidity session {name} (UTC {hour}:xx) — size={mult:.0%}")
            return {
                "name": name,
                "hour_utc": hour,
                "trade": trade,
                "size_mult": mult,
                "spread_threshold": max_spread,
            }
    # Fallback (shouldn't happen — all hours covered)
    return {"name": "unknown", "hour_utc": hour, "trade": False, "size_mult": 0.0, "spread_threshold": 0.06}


def is_dead_session() -> bool:
    """Quick check: are we in low-liquidity hours?"""
    session = get_session()
    return session["size_mult"] < 0.50
