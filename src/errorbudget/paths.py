"""Where data and results live. Set ERRORBUDGET_HOME to keep them outside the checkout."""

import os
from pathlib import Path

HOME = Path(os.environ.get("ERRORBUDGET_HOME", Path(__file__).resolve().parents[2]))
DATA = HOME / "data"
RAW = DATA / "raw"
RESULTS = HOME / "results"
