#!/usr/bin/env python3
"""Official GR00T server with acknowledged per-episode RNG reset."""

from __future__ import annotations

import argparse
import random


def seed_runtime(seed: int) -> dict:
    import numpy as np
    import torch

    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    return {"benchmark_seed": seed, "benchmark_seed_protocol": "paired-key-sha256-v1"}


def main() -> None:
    from gr00t.data.embodiment_tags import EmbodimentTag
    from gr00t.policy.gr00t_policy import Gr00tPolicy
    from gr00t.policy.server_client import PolicyServer

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-path", required=True)
    parser.add_argument("--embodiment-tag", default="LIBERO_PANDA")
    parser.add_argument("--device", required=True)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, required=True)
    args = parser.parse_args()

    class PairedGr00tPolicy(Gr00tPolicy):
        def reset(self, options=None):
            info = super().reset(options)
            if options is not None and "benchmark_seed" in options:
                info.update(seed_runtime(int(options["benchmark_seed"])))
            return info

    policy = PairedGr00tPolicy(
        embodiment_tag=EmbodimentTag.resolve(args.embodiment_tag),
        model_path=args.model_path, device=args.device, strict=True,
    )
    with PolicyServer(policy=policy, host=args.host, port=args.port) as server:
        server.run()


if __name__ == "__main__":
    main()
