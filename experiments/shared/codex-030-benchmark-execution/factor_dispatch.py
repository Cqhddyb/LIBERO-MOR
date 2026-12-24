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


# After one node reboot, the first two completed blocks on each lane are fixed by
# the original receipts, never discovered by globbing for whatever happens to exist.
PREFIX = {
    ('A0',0,0): 'ea0ed47bf7b03ccafe0841e315f85ac006732f2e4e65176d175d8f1048233704',
    ('A0D0',60701,1200): '6fc489f350f039fa5f9534364f5bf906e1a96f9490d7478b8388860d6743e3a0',
    ('A1',0,0): '8c905b1a2c7c07e5eed699ace97d79f2a466fe4ae288e5101217f49448d46a1a',
    ('A0D1',60702,1200): '2c6a2f60dd551b69a082a4f8b7632cc8597967349dcfc11d89c4421f508285cd',
    ('A1D0',60703,1200): '06f25e8569349430fa7b8ca63461cf6c9980fa5df994b273c3893ce68edd77a2',
    ('A1D1',60703,1200): '4df8f207a1a06ff91b9d3f673788da8c0053567744d1f50ce47a4a1255fdf518',
}


def recheck(report, root, key):
    require(key in PREFIX and digest_file(root/folder_name(key)/'run.json') == PREFIX[key], 'Prior run ID')
    require(perform(report, root, key)['rows'][0]['run'] == PREFIX[key], 'Prior audit drift')


def prepare_prefix(report, prior, logs, out):
    require(digest_file(report) == '2a1cc2646d5e444c4817e21c397abb7464f3964da19ca91cbff1065c654fb6cb',
            'Training ID')
    require(not any(out.iterdir()) and __debug__, 'Require a new empty output root')
    require({key for lane in lanes() for key in lane[:2]} == PREFIX.keys(), 'Prefix schedule')
    for i, schedule in enumerate(lanes()):
        # A power loss can leave a binary tail. Only complete, exact ASCII audit lines count.
        lines = (logs/f'part{i}.log').read_bytes().split(b'\n')[:-1]
        saved = [line.split() for line in lines if line.startswith(b'AUDITED ')]
        expected = [[str(v).encode() for v in ('AUDITED', *k, PREFIX[k])] for k in schedule[:2]]
        require(saved == expected, 'Prior log receipts')
    files = {'dev.jsonl', 'clean.jsonl', 'replay.json', 'run.json'}
    for key in PREFIX:
        folder = prior/folder_name(key)
        require(not folder.is_symlink() and {p.name for p in folder.iterdir()} == files and
                all((folder/f).is_file() and not (folder/f).is_symlink() for f in files), 'Prior block members')
        recheck(report, prior, key)
    for key in PREFIX:
        dst = out/folder_name(key)
        dst.mkdir(mode=0o700)
        for name in files:
            with (dst/name).open('xb') as f:
                f.write((prior/dst.name/name).read_bytes())
        recheck(report, out, key)
    print('RECHECKED_PREFIX', len(PREFIX), flush=True)


def lane(args):
    require(args.gpu >= 0 and args.out.is_dir() and __debug__, 'GPU and fresh root required')
    bindings(json.loads(args.report.read_bytes()))
    schedule = lanes()[args.lane]
    if args.resume_verified:
        require(args.gpu == 4 + args.lane, 'Lane device changed')
        for key in schedule[:2]:
            recheck(args.report, args.out, key)
            print('RECHECK', *key, flush=True)
            print('AUDITED', *key, PREFIX[key], flush=True)
        schedule = schedule[2:]
    for arm, seed, step in schedule:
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
    p.add_argument('--prepare-prefix', type=Path, nargs=2, metavar=('PRIOR', 'LOGS'))
    p.add_argument('--resume-verified', action='store_true')
    a = p.parse_args()
    if a.lane is None:
        require(not a.resume_verified, 'Resume only on a lane')
        preflight(a.training, a.report)
        if a.prepare_prefix:
            prepare_prefix(a.report, *a.prepare_prefix, a.out)
    else:
        require(a.prepare_prefix is None, 'Prepare all lanes before dispatch')
        lane(a)
