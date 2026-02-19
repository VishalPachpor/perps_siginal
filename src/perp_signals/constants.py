"""
Package-level constants used by the signal layers.

These were previously pulled from the Polymarket bot's config.py.
Moving them here makes the signal package fully self-contained.
Override via env vars if needed.
"""
import os

# Volume profile tick size (layer5_microstructure.py, layer5_vp.py)
# Volume profile tick size (layer5_microstructure.py, layer5_vp.py)
# Used for bucketing, not necessarily exchange tick size
VP_TICK = {
    'ETH': 0.05,
    'BTC': 1.0,
    'SOL': 0.01,
}

# BTC/ETH correlation beta (layer3_correlation.py)
# BTC/ETH correlation beta (layer3_correlation.py)
# Default keys, can be extended
BETA = {
    'ETH': 0.85,
    'SOL': 0.75,
    'BTC': 1.0,  # BTC vs BTC is 1.0
}
