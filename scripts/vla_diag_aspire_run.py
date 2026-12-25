"""CLI for the ASPIRE interoperability and RUA pilot receipt boundary."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parents[1] / "experiments/shared/codex-036-rua-aspire-interop"
sys.path.insert(0, str(HERE))

from aspire_run import main


if __name__ == "__main__":
    main()
