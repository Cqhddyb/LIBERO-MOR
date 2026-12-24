"""Run one registered evaluation lane from a fully audited training root. No auto-retries."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import time

from dev_corpus import digest_file
from dev_home import HERE, require
from factor_audit import summary
from factor_eval_spec import run_keys
from factor_rollout_audit import CORPUS, bindings, folder_name, perform
from factor_spec import ARMS, BUDGETS, SEEDS


def lanes():
    schedules = [[('A0',0,0)], [('A1',0,0)], []]
    for j, seed in enumerate(SEEDS):
        for step in reversed(BUDGETS):
            for arm in ARMS[j:] + ARMS[:j]:
                schedules[j].append((arm, seed, step))
    require(sorted(sum(schedules, [])) == sorted(run_keys()), 'Schedule mismatch')
    return schedules


def preflight(training, report):
    doc = json.loads(report.read_bytes())
    require(len(bindings(doc)) == 26 and summary(training, CORPUS) == doc, 'Training audit mismatch')
    print('TRAINING_OK', digest_file(report), flush=True)


def lane(args):
    require(args.gpu >= 0 and args.out.is_dir() and __debug__, 'GPU and fresh root required')
    bindings(json.loads(args.report.read_bytes()))
    for arm, seed, step in lanes()[args.lane]:
        key = arm, seed, step
        dst = args.out/folder_name(key)
        require(not dst.exists(), 'Refusing to reuse a prior result')
        print('START', *key, flush=True)
        subprocess.run([sys.executable, '-u', str(HERE/'factor_eval.py'), '--gpu', str(args.gpu),
                        '--worker-python', args.worker_python, '--base', str(args.base),
                        '--training', str(args.training), '--arm', arm, '--seed', str(seed),
                        '--step', str(step), '--corpus-sha', CORPUS, '--out', str(dst)], check=True)
        perform(args.report, args.out, key)
        print('AUDITED', *key, digest_file(dst/'run.json'), flush=True)
        time.sleep(7)  # Allow CUDA process teardown before the next strict idle check.


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('training','report'):
        p.add_argument('--'+name, type=Path, required=True)
    p.add_argument('--lane', type=int, choices=range(3))
    p.add_argument('--gpu', type=int)
    p.add_argument('--worker-python')
    p.add_argument('--base', type=Path)
    p.add_argument('--out', type=Path)
    a = p.parse_args()
    if a.lane is None:
        preflight(a.training, a.report)
    else:
        lane(a)
