"""AT09z CLI for the non-official ASPIRE-compatible Atlas boundary."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "experiments/shared/codex-031-atlas"))
import aspire_compat as compat


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("plan", "self-test", "manifest"))
    parser.add_argument("--policy", type=Path)
    parser.add_argument("--upstream-revision", default="fa00f0e")
    parser.add_argument("--adapter-revision", default="fb72245")
    parser.add_argument("--policy-id")
    parser.add_argument("--observation-key", action="append",
                        default=["exam/instruction", "view/front/rgb"])
    args = parser.parse_args()
    if args.mode == "plan":
        result = compat.plan()
    elif args.mode == "self-test":
        result = compat.self_test()
    else:
        if args.policy is None:
            parser.error("manifest requires --policy")
        result = compat.build_manifest(
            args.policy,
            upstream_revision=args.upstream_revision,
            adapter_revision=args.adapter_revision,
            observation_keys=args.observation_key,
            policy_id=args.policy_id,
        )
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
