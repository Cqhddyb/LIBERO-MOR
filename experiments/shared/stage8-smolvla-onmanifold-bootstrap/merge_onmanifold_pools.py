"""Merge sharded on-manifold SmolVLA rollout pools into verified manifests and collection summary."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(SHARED / 'claude-003'))
sys.path.insert(0, str(SHARED / 'claude-004'))

from collect_clean_safe_demos import is_sealed_prompt_or_target  # noqa: E402
from collect_dev_demos import DEV_TASK_NAMES, DEV_TASKS, SEALED_TASKS, sha256_bytes  # noqa: E402
from collect_onmanifold_rollouts import (  # noqa: E402
    ACTION_SOURCE_TAG,
    POOL_FOR_MODE,
    compute_action_manifold_stats,
)


def merge_pool(pool_dir: Path, shard_meta_paths: list[Path], expected_episodes: int = 80) -> tuple[dict, dict]:
    episodes: list[dict] = []
    shard_stats: dict[str, dict] = {}
    action_arrays: list[np.ndarray] = []
    teacher_names = set()
    teacher_shas = set()
    modes = set()

    for sp in sorted(shard_meta_paths):
        doc = json.loads(sp.read_text(encoding='utf-8'))
        assert doc['sealed_holdout_touched'] is False
        assert doc['diagnostic_tasks_touched'] is False
        assert doc['sealed_prompt_strings_present'] is False
        assert doc['action_source'] == ACTION_SOURCE_TAG
        teacher_names.add(doc['teacher_name'])
        teacher_shas.add(doc['teacher_weights_sha256'])
        modes.add(doc['mode'])
        key = f't{doc["task_id"]}_{doc["cell"]}'
        shard_stats[key] = dict(
            collected=doc['collected_episodes'],
            unique_inits=doc['unique_inits'],
            fallback_extra_seeds=doc['fallback_extra_seeds'],
            attempts_total=doc['attempts_total'],
            pass_rate=doc['pass_rate'],
            mean_frames=doc['manifold_stats']['mean_frames'],
            p95_abs_xyz=doc['manifold_stats']['p95_abs_xyz'],
            box_clip_080_frac=doc['manifold_stats']['box_clip_080_frac'],
        )
        for ep in doc['episodes']:
            assert int(ep['task_id']) in DEV_TASKS
            assert ep['source_task'] in DEV_TASK_NAMES
            assert not is_sealed_prompt_or_target(ep['task'], ep['target']), ep
            assert ep['strict_verified'] is True
            assert int(ep['max_other_run']) < 3
            assert ep['action_source'] == ACTION_SOURCE_TAG
            npz_path = pool_dir / ep['file']
            assert npz_path.is_file(), f'Missing npz file: {npz_path}'
            with np.load(npz_path) as arr:
                act = arr['action'].copy()
                assert act.shape[0] == int(ep['frames']) and act.shape[1] == 7
                action_arrays.append(act)
            episodes.append(ep)

    assert len(teacher_names) == 1 and len(modes) == 1
    mode = next(iter(modes))
    pool_name = POOL_FOR_MODE[mode]
    assert len(episodes) == expected_episodes, (pool_name, len(episodes), expected_episodes)

    episodes.sort(key=lambda e: (int(e['task_id']), e['cell'], int(e['init_index']), int(e['seed_attempt'])))
    manifold_stats = compute_action_manifold_stats(action_arrays)
    by_cell: dict[str, int] = {}
    for e in episodes:
        by_cell[e['cell']] = by_cell.get(e['cell'], 0) + 1
    orig_n = by_cell.get('original_A', 0) + by_cell.get('original_B', 0)
    swap_n = by_cell.get('swapped_A', 0) + by_cell.get('swapped_B', 0)
    assert orig_n == swap_n, (pool_name, orig_n, swap_n)

    manifest = dict(
        schema='stage8-onmanifold-pool-manifest-v1',
        pool=pool_name,
        mode=mode,
        teacher_name=next(iter(teacher_names)),
        teacher_weights_sha256=next(iter(teacher_shas)),
        action_source=ACTION_SOURCE_TAG,
        dev_tasks_only=sorted({int(e['task_id']) for e in episodes}),
        sealed_holdout_touched=False,
        diagnostic_tasks_touched=False,
        sealed_prompt_strings_present=False,
        trim_settled_frames=10,
        max_other_run_bound=2,
        num_episodes=len(episodes),
        total_frames=sum(int(e['frames']) for e in episodes),
        manifold_stats=manifold_stats,
        episodes=episodes,
    )
    m_bytes = (json.dumps(manifest, indent=2) + '\n').encode('utf-8')
    (pool_dir / 'manifest.json').write_bytes(m_bytes)

    pool_summary = dict(
        pool=pool_name,
        mode=mode,
        teacher_name=manifest['teacher_name'],
        teacher_weights_sha256=manifest['teacher_weights_sha256'],
        action_source=ACTION_SOURCE_TAG,
        num_episodes=manifest['num_episodes'],
        total_frames=manifest['total_frames'],
        by_cell=by_cell,
        original_vs_swapped=[orig_n, swap_n],
        task_ids=manifest['dev_tasks_only'],
        total_unique_task_inits=sum(s['unique_inits'] for s in shard_stats.values()),
        total_attempts=sum(s['attempts_total'] for s in shard_stats.values()),
        sealed_prompt_strings_present=False,
        manifold_stats=manifold_stats,
        manifest_sha256=sha256_bytes(m_bytes),
        shards=shard_stats,
    )
    return manifest, pool_summary


def main() -> int:
    parser = argparse.ArgumentParser(description='Merge sharded on-manifold rollout pools.')
    parser.add_argument('--work-dir', required=True)
    parser.add_argument('--summary-out', required=True)
    parser.add_argument('--expected-per-pool', type=int, default=80)
    args = parser.parse_args()

    work = Path(args.work_dir).resolve()
    pools_summary = {}
    for mode, pool_name in POOL_FOR_MODE.items():
        pdir = work / 'demos' / pool_name
        shards = sorted((work / 'shards' / pool_name).glob('*.json'))
        assert len(shards) == 8, f'Expected 8 shards for {pool_name}, found {len(shards)}'
        _, psum = merge_pool(pdir, shards, expected_episodes=args.expected_per_pool)
        pools_summary[pool_name] = psum

    summary = dict(
        schema='stage8-onmanifold-bootstrap-collection-summary-v1',
        accepted=True,
        action_source=ACTION_SOURCE_TAG,
        dev_tasks=list(DEV_TASKS),
        dev_task_names=list(DEV_TASK_NAMES),
        diagnostic_tasks_touched=False,
        sealed_holdout_tasks=list(SEALED_TASKS),
        sealed_holdout_touched=False,
        sealed_prompt_strings_present=False,
        trim_settled_frames=10,
        max_other_run_bound=2,
        reference_manifold_benchmarks=dict(
            human_teleop_dev0_2=dict(
                num_episodes=135,
                total_frames=20692,
                mean_frames=153.3,
                mean_abs_xyz=[0.1848, 0.3376, 0.3537],
                p95_abs_xyz=[0.5545, 0.8223, 0.9375],
                mean_abs_jerk_xyz=0.0324,
            ),
            scripted_oracle_d_swap_trim=dict(
                num_episodes=80,
                total_frames=16180,
                mean_frames=202.25,
                mean_abs_xyz=[0.1237, 0.2374, 0.2689],
                p95_abs_xyz=[0.8, 0.8, 0.8],
                mean_abs_jerk_xyz=0.0227,
            ),
        ),
        pools=pools_summary,
    )
    out = Path(args.summary_out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
    print('STAGE8_ONMANIFOLD_POOLS_MERGED', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
