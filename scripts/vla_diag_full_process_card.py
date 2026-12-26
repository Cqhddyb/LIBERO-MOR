"""CLI wrapper for the canonical full-process Diagnostic Card contract."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parents[1] / "experiments/shared/codex-041-full-process-diagnostic-card"
sys.path.insert(0, str(HERE))
from full_process_card import main  # noqa: E402

if __name__ == "__main__":
    main()
