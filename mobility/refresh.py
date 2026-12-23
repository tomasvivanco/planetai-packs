"""Fetch the mobility figures and keep them in out/mobility/, where adapter.py reads them.

    planetai run mobility refresh                 every mode that is due
    planetai run mobility refresh cycling rail    these modes, due or not
    planetai run mobility refresh status          what each mode holds, how old it is and what is missing
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mobility_refresh  # noqa: E402

if __name__ == "__main__":
    mobility_refresh.main(sys.argv[1:])
