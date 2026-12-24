"""No training or tested policy. Check the CPU worker on two allowed training controls."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import multiprocessing
import os
from pathlib import Path

import numpy as np

from factor_eval import baseline, replay, rollout, v
from factor_eval_spec import CLEAN_ASSET_ID, asset_id, controls
from dev_corpus import directory, digest_file, summarize
from dev_home import LIB, require, source


def precheck(root, report):
    require(__debug__ and os.environ.get('CUDA_VISIBLE_DEVICES') == '', 'CPU only')
    import audit
    from libero.libero import get_libero_path
    from run_multimodel_core_and_pace import run_core560_shard
    require(asset_id(LIB) == CLEAN_ASSET_ID and all(Path(get_libero_path(k)).resolve() == (LIB/folder).resolve()
            for k,folder in [('bddl_files','bddl_files'),('init_states','init_files')]), 'Asset identity')
    doc = json.loads(report.read_bytes())
    require(summarize(doc['rows']) == doc['summary'], 'Wrong corpus')
    rows = {tuple(r['key']): r for r in doc['rows']}
    keys = controls('D1')[:2]
    require(keys == [(0,25,'swapped',a) for a in 'AB'], 'Control drift')
    refs = baseline()
    name, _, states = source(0)
    env = audit.make_env(name)
    try:
        with ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context('spawn')) as pool:
            for j, key in enumerate(keys):
                ref = refs[0,25][1][j][:4]
                p = root / directory(key) / 'action.npy'
                require(digest_file(p) == rows[key]['files']['action'], 'Wrong action file')
                actions = np.load(p, allow_pickle=False).astype(np.float32)
                other = pool.submit(replay, key, ref, actions)
                local = rollout(env, states, key, ref, actions=actions)
                require(local == other.result(timeout=240), 'Spawn replay drift')
                print('paired', j, local['actions'], local['physics'], local['terminal'])
    finally:
        env.close()
    print('CPU_PREFLIGHT_OK', CLEAN_ASSET_ID)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root', required=True, type=Path)
    ap.add_argument('--report', required=True, type=Path)
    args = ap.parse_args()
    precheck(args.root, args.report)
