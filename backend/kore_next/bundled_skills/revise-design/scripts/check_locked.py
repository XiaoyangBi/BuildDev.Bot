#!/usr/bin/env python3
"""Compatibility entry point: ``check_locked.py --axis <axis>`` now runs ``check_dna.py``.

The trait-by-trait check moved to ``check_dna.py``, which reads the Design DNA block and
also knows the quick-action presets (``--action neighbors|bolder|warmer|quiet|night|wildcard``).
This file keeps older instructions working; new instructions call ``check_dna.py`` directly.
"""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.argv[0] = str(Path(__file__).with_name("check_dna.py"))
    runpy.run_path(sys.argv[0], run_name="__main__")
