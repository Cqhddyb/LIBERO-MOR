"""CLI wrapper for the score-free ASPIRE-to-VLA-Diag binding."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parents[1] / "experiments/shared/codex-040-rua-aspire-vla-binding"
sys.path.insert(0, str(HERE))
from aspire_binding import main  # noqa: E402

if __name__ == "__main__":
    main()
