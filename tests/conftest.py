"""pytest setup: balance.py is loaded by path into sys.modules once, like main.py does."""

import sys

from mortui.core import loader

if "balance" not in sys.modules:
    loader.load_balance()
