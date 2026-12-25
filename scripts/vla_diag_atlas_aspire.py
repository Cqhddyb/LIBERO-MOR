"""AT09y CLI for the bounded ASPIRE-inspired Atlas RUA profile."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "experiments/shared/codex-031-atlas"))
import aspire_profile as profile


def serve(phase):
    session = profile.Session(phase=phase, seed=0, instruction="Place pudding in the basket.",
                              executor=profile.FixtureExecutor(goal="basket"),
                              skills={"pick-and-place-v1": "Check before grasp and after placement."})
    print(json.dumps({"kind": "handshake", "value": session.handshake()}, separators=(",", ":")), flush=True)
    for line in sys.stdin:
        if line.strip() == "QUIT":
            return
        request = json.loads(line)
        try:
            response = session.request(request)
        except ValueError as exc:
            response = {"kind": "error", "protocol": profile.PROTOCOL, "phase": phase,
                        "error": str(exc)}
        print(json.dumps(response, sort_keys=True, separators=(",", ":")), flush=True)
        if session.closed:
            print(json.dumps({"kind": "receipt", "value": session.receipt()}, sort_keys=True,
                             separators=(",", ":")), flush=True)
            return


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("plan", "self-test", "serve"))
    parser.add_argument("--phase", choices=profile.PHASES, default="playground")
    args = parser.parse_args()
    if args.mode == "plan":
        print(json.dumps(profile.plan(), indent=2))
    elif args.mode == "self-test":
        print(json.dumps(profile.self_test(), indent=2))
    else:
        serve(args.phase)


if __name__ == "__main__":
    main()
