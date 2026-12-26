"""CLI wrapper for the score-free ASPIRE condition profile compiler."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parents[1] / "experiments/shared/codex-067-rua-aspire-condition-profile"
sys.path.insert(0, str(HERE))
from aspire_condition_profile import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
