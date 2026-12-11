"""Refresh Rare Beauty by Selena Gomez."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from refresh_brand import main

if __name__ == "__main__":
    sys.argv[1:1] = ["--brand-number", "230"]
    main()
