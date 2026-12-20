"""Evaluator for Stage 8 SmolVLA On-Manifold Policy-Bootstrapped Repair.

Reuses the exact frozen diagnostic evaluator (unseen tasks 3-6, 160 E0 + 48 E1 + 48 E4-static = 256
trajectories/arm) and detailed per-task 4-suite unsealed clean retention evaluator (37 tasks x 5 seeds = 185
episodes/arm, strictly excluding sealed holdout tasks 7-9).
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
sys.path.insert(0, str(SHARED / 'claude-003'))
sys.path.insert(0, str(SHARED / 'claude-004'))

from eval_stage8_clean_safe import run_clean_retention_detailed  # noqa: E402
from eval_stage8_smolvla import run_diagnostic_mode  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description='Stage 8 on-manifold bootstrap SmolVLA evaluator.')
    parser.add_argument('--eval-mode', required=True, choices=('diagnostic', 'clean_retention'))
    parser.add_argument('--arm', required=True)
    parser.add_argument('--checkpoint', required=True)
    parser.add_argument('--horizon', type=int, default=10)
    parser.add_argument('--work-dir', default='.')
    parser.add_argument('--groups', nargs='*', default=[])
    parser.add_argument('--clean-seeds', type=int, default=5)
    parser.add_argument('--clean-out', default='')
    args = parser.parse_args()
    if args.eval_mode == 'diagnostic':
        return run_diagnostic_mode(args)
    assert args.clean_out, '--clean-out required for clean_retention'
    return run_clean_retention_detailed(args)


if __name__ == '__main__':
    raise SystemExit(main())
