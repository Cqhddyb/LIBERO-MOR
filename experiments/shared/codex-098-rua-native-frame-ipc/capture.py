"""One renderer capture, not an additional model rollout."""
import argparse
import gzip
import json
from pathlib import Path
import sys

import numpy as np

D = Path(__file__).resolve().parents[1] / 'codex-096-pi05-fixed-horizon-paired'
sys.path.insert(0, str(D))
from fixed_plan import digest, load, require, text_hash
from fixed_rollout import CAMERAS, LIBERO, array_hash, policy_view, settle, state_hash

KEY = 'libero_spatial-01-i16-clean'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trace', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    plan, entries = load()
    row = next(r for r in plan['rows'] if r['id'] == KEY)
    trace = json.loads(gzip.decompress(args.trace.read_bytes()))
    require(trace['row'] == row and trace['plan_sha256'] == digest(plan) and not args.output.exists(),
            'wrong source or repeat attempt')
    entry = entries[row['variant_id']]
    bddl = LIBERO/'bddl_files'/entry['bddl_file']
    require(text_hash(bddl) == trace['bddl_sha256'], 'asset changed')
    from libero.libero.envs import OffScreenRenderEnv
    env = OffScreenRenderEnv(bddl_file_name=str(bddl), camera_heights=256, camera_widths=256,
                             render_gpu_device_id=0, hard_reset=False, multimodal_seed=2026,
                             benchmark_distractor_pool=0)
    try:
        images, _ = policy_view(settle(env, entry, row))
        fingerprint = state_hash(env)
        require(fingerprint == trace['initial_state_sha256'], 'different settled state')
        with args.output.open('xb') as f:
            np.savez_compressed(f, **images, initial_state_sha256=fingerprint)
        print(KEY, {k:array_hash(images[k]) == trace['frames'][0]['images'][k] for k in CAMERAS})
    finally:
        env.close()


if __name__ == '__main__':
    main()
