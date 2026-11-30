"""Source checkout entry point; also used by PyInstaller."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from isaac.app import main

if __name__ == "__main__":
    raise SystemExit(main())
