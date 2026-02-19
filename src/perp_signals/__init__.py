"""
perp_signals — venue-agnostic 6-layer signal stack for crypto scalping bots.

Each bot must register its buffer ONCE at startup:
    import perp_signals
    from data.buffer import buffer
    perp_signals.set_buffer(buffer)

Then import signal layers normally:
    from perp_signals.layer1_mtf import get_mtf_bias
    from perp_signals.layer6_cvd import compute_cvd
"""
from perp_signals._registry import set_buffer, get_buffer
from perp_signals.constants import VP_TICK, BETA

__version__ = "0.1.0"
__all__ = ['set_buffer', 'get_buffer', 'VP_TICK', 'BETA']
