"""
Package-level constants used by the signal layers.

These were previously pulled from the Polymarket bot's config.py.
Moving them here makes the signal package fully self-contained.
Override via env vars if needed.
"""
import os

# Volume profile tick size (layer5_microstructure.py, layer5_vp.py)
VP_TICK = float(os.getenv('SIGNALS_VP_TICK', '0.01'))

# BTC/ETH correlation beta (layer3_correlation.py)
BETA = float(os.getenv('SIGNALS_BETA', '0.85'))
