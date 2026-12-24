"""Stage 8 claude-004 SmolVLA evaluator (unseen diagnostic tasks 3-6 + 4-suite clean retention with per-task breakdown).

Reuses eval_stage8_smolvla's diagnostic rollout engine while recording per-task clean retention counts
across the 37 unsealed LIBERO tasks (strictly excluding libero_object tasks 7-9: orange_juice, salad_dressing, tomato_sauce).
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import random
import sys
import time

import numpy as np

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
sys.path.insert(0, str(SHARED / 'claude-003'))

from train_stage8_smolvla import SEALED_TASK_STRINGS
from eval_stage8_smolvla import (  # noqa: E402
    SEALED_SOURCE_TASKS,
    SUITES,
    TASK_MAX_STEPS,
    _sim,
    assert_clean_task_unsealed,
    load_smolvla,
    run_diagnostic_mode,
    sha256_file,
)


def run_clean_retention_detailed(args) -> int:
    import torch
    from libero.libero import benchmark as libero_bench
    from libero.libero.envs import OffScreenRenderEnv
    from libero.libero.benchmark.vla_adapters import make_vla_observation

    gpu = os.environ['CUDA_VISIBLE_DEVICES']
    assert gpu.isdigit() and gpu == os.environ['MUJOCO_EGL_DEVICE_ID']
    ckpt_dir = Path(args.checkpoint).resolve()
    weights_sha = sha256_file(ckpt_dir / 'model.safetensors')
    policy = load_smolvla(ckpt_dir, args.horizon)
    gpu_name = torch.cuda.get_device_name()

    _, ev, _, _, _ = _sim()
    bench_dict = libero_bench.get_benchmark_dict()
    t0 = time.perf_counter()
    by_suite = {}
    by_task = {}

    for suite in SUITES:
        suite_obj = bench_dict[suite]()
        max_steps = TASK_MAX_STEPS[suite]
        s_ok = 0
        s_tot = 0
        suite_tasks = {}
        # Skip reserved task IDs before any task lookup, not only after reading a name.
        for tid in range(7 if suite == 'libero_object' else suite_obj.n_tasks):
            task = suite_obj.get_task(tid)
            tname = task.name
            if suite == 'libero_object' and tname in SEALED_SOURCE_TASKS:
                continue
            assert_clean_task_unsealed(suite, tname)
            if task.language.strip().lower() in SEALED_TASK_STRINGS:
                raise ValueError('Reserved instruction')
            bddl_file = str(ev.LIB / 'bddl_files' / task.problem_folder / task.bddl_file)
            init_states = suite_obj.get_task_init_states(tid)
            env = OffScreenRenderEnv(
                bddl_file_name=bddl_file,
                camera_heights=256,
                camera_widths=256,
                render_gpu_device_id=int(gpu),
            )
            t_ok = 0
            try:
                for seed_idx in range(args.clean_seeds):
                    ep_seed = 60300 + 1000 * SUITES.index(suite) + 10 * tid + seed_idx
                    env.seed(seed_idx)
                    env.reset()
                    obs = env.set_init_state(init_states[seed_idx])
                    for _ in range(10):
                        obs, _, _, _ = env.step([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, -1.0])
                    random.seed(ep_seed)
                    np.random.seed(ep_seed)
                    torch.manual_seed(ep_seed)
                    torch.cuda.manual_seed_all(ep_seed)
                    policy.reset()

                    success = False
                    for _step in range(1, max_steps + 1):
                        vla_obs = make_vla_observation(obs, task.language)
                        act = np.asarray(policy.predict(vla_obs), dtype=np.float32).copy()
                        obs, _, done, _ = env.step(act.tolist())
                        if done:
                            success = True
                            break
                    t_ok += int(success)
                    s_ok += int(success)
                    s_tot += 1
            finally:
                env.close()
            suite_tasks[tname] = dict(task_id=tid, success=t_ok, total=args.clean_seeds, sr=round(t_ok / max(1, args.clean_seeds), 4))
        by_suite[suite] = dict(success=s_ok, total=s_tot, sr=round(s_ok / max(1, s_tot), 4))
        by_task[suite] = suite_tasks
        print(f'[{args.arm} clean] {suite}: {s_ok}/{s_tot} ({100.0 * s_ok / max(1, s_tot):.1f}%)', flush=True)

    tot_ok = sum(v['success'] for v in by_suite.values())
    tot_n = sum(v['total'] for v in by_suite.values())
    assert tot_n == 37 * args.clean_seeds, (tot_n, 37 * args.clean_seeds)

    out = dict(
        schema='claude-004-clean-retention-v1',
        arm=args.arm,
        weights_sha256=weights_sha,
        horizon=args.horizon,
        gpu=gpu_name,
        sealed_holdout_tasks_excluded=sorted(SEALED_SOURCE_TASKS),
        sealed_holdout_touched=False,
        unsealed_tasks=37,
        seeds_per_task=args.clean_seeds,
        overall=dict(success=tot_ok, total=tot_n, sr=round(tot_ok / max(1, tot_n), 4)),
        by_suite=by_suite,
        by_task=by_task,
        elapsed_s=round(time.perf_counter() - t0, 2),
    )
    out_path = Path(args.clean_out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, indent=2) + '\n', encoding='utf-8')
    print(f'[{args.arm} clean DONE] overall={tot_ok}/{tot_n} ({100.0 * tot_ok / tot_n:.2f}%)', flush=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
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
