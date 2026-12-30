"""Independent raw-integer cross-check of the fixed nine-report example from Git history."""
from collections import Counter
from fractions import Fraction
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CUTOFF = '1ecf66624e3fc9bda1fc23a0105fe3e3dc147834'
INDEX = '2974ecb7cc4ecd57053cab61329c5f293e0b19f345af7863aff5fac82894e8da'
CARD = '84dcd35e3cf2f2b803e1446129b61f50e6216089d8635b4ff7096353a48f36fc'


def git(*args):
    env = dict(os.environ, GIT_ALLOW_PROTOCOL='', GIT_NO_LAZY_FETCH='1')
    return subprocess.check_output(['git', '--no-replace-objects', *args], env=env, cwd=ROOT, timeout=45)


def digest(x):
    return sha256(json.dumps(x, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def same(x, y):
    if digest(x) != digest(y):
        raise ValueError('archive and record disagree')


def audit():
    index = json.loads((HERE/'index.json').read_bytes())
    card = json.loads((HERE/'card.json').read_bytes())
    same([digest(index), digest(card), card['seal'], card['score']], [INDEX, CARD, INDEX, None])
    files = [f'experiments/shared/codex-332-rua-tabletop-transfer/receipts/8b-{k:02d}/report.json'
             for k in range(9)]
    commits = git('log', '-9', '--format=%H', CUTOFF, '--', *files).decode().splitlines()[::-1]
    times, sums = Counter(), Counter()
    for i, (path, rev) in enumerate(zip(files, commits, strict=True)):
        same(git('diff', '--name-status', rev+'^', rev, '--', path).decode().strip(), 'A\t'+path)
        raw = json.loads(git('show', rev+':'+path))
        same(digest(raw), index['blocks'][i]['report'])
        same([raw['block'], raw['parent'], raw['participant'], raw['participant_score']],
             [i, index['parent'], '8B', None])
        boundary, call = raw['grants']['by_boundary'], raw['calls']
        # Count sessions reaching 1, 2 or 3 returns, rather than subtracting invalids.
        n, two, three = boundary
        due = (n-two) + 2*(two-three) + 3*three
        same([raw['positions'], raw['grants']['issued'], raw['grants']['returned_on_tick'], call['count'],
              raw['ticks'], raw['sim_ns']], [n, due, due, 2*n+two, 280*due, due*14_000_000_000])
        times.update(raw['intervals_ns'])
        sums.update(n=n, due=due, calls=2*n+two, repeats=call['count']-call['distinct'],
                    wall=raw['control_wall_ns'], wait=raw['wait_ns'], exchange=call['exchange_ns'],
                    service=call['service_within_exchange_ns'])
    same(dict(times), card['intervals_ns'])
    same([sums[k] for k in ['n','due','calls','repeats']], [card['grants']['positions'], card['grants']['issued'],
          card['calls']['count'], card['calls']['within_block_repeats']])
    parts = card['disjoint_ns']
    running = 0
    for part, total in [('service', sums['service']), ('exchange_excluding_service', sums['exchange']),
                        ('wait_outside_exchange', sums['wait']), ('control_outside_wait', sums['wall']),
                        ('online_outside_control', times['online_including_setup']),
                        ('other_management', sum(times.values())-times['independent_replay']),
                        ('independent_replay', sum(times.values()))]:
        running += parts[part]
        same(running, total)
    sim = sums['due']*14_000_000_000
    same([card['sim_ns'], card['wait_ns'], card['ticks']], [sim, sums['wait'], sim//50_000_000])
    for name, duration in [('control', sums['wall']), ('online_including_setup', times['online_including_setup']),
                           ('manager_including_verification', running)]:
        ratio = Fraction(sim, duration)
        same(card['wall'][name], dict(ns=duration, sim_per_wall=float(ratio), wall_minus_sim_ns=duration-sim))
        print(f'{name}: {duration/1e9:.3f} s, simulated / wall = {float(ratio):.6f}')
    print(f"waiting: {sums['wait']/sums['n']/1e9:.3f} s/position, {sums['wait']/sums['wall']:.2%} of control")
    print('verified nine report additions; no outcomes')


if __name__ == '__main__':
    audit()
