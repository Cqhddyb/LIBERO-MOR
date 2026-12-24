"""Fail-closed private 07c checks. Projection contains no instruction or action arrays."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

from dev_home import HERE, SHARED, LAYOUTS, require
from dev_corpus import digest_file
from dev_visibility import baseline
from factor_data import write
from factor_eval_spec import BASELINES, clean_sentinel, dev_keys, run_keys
from factor_model import BACKBONE
from smolvla_external import INTERFACE

sys.path[:0] = [str(SHARED.parents[1]/'scripts'), str(SHARED/'vla-diag-four-suite-core-probes')]
from motion_trace import receipt
from vla_diag_motion import target_summary

CORPUS = 'b65858f783dfe9682f87455a13de22a7ec45d1f8619e98445bd3b730d9c535d3'
DEV_FIELDS = ('first', 'strict', 'other_run3', 'followed', 'strict20', 'lost', 'endpoint_contact',
              'grasp', 'lift', 'transport', 'carried_clear', 'regrasp', 'partner_terminal')


def read(p):
    return json.loads(p.read_bytes())


def lines(p):
    return [json.loads(line) for line in p.read_bytes().splitlines()]


def bindings(training):
    require(training['schema'] == 'dev-factor-fits-v1' and training['corpus'] == CORPUS and
            training['matched_stochastic_streams'] is True and training['backbone'] == BACKBONE['model.safetensors'],
            'Unverified training')
    runs = {(a,0,0): training['backbone'] for a in BASELINES}
    for run in training['runs']:
        for row in run['snapshots']:
            k = run['arm'], run['seed'], row['step']
            require(k not in runs and re.fullmatch('[a-f0-9]{64}', row['weights']), 'Repeated run')
            runs[k] = row['weights']
    require(set(runs) == set(run_keys()) and len(set(runs.values())) == 25, 'Incomplete weight bindings')
    return runs


def metrics(r, key, refs, state_ids):
    t, i, layout, letter = key
    ref = refs[t,i][LAYOUTS.index(layout)]['AB'.index(letter)]
    require(r['key'] == list(key) and r['cpu'] is True and r['horizon'] == 235 and r['handover'] == ref[0],
            'Wrong key, clock, CPU or state')
    require(state_ids.setdefault((t,i), r['state8']) == r['state8'] and
            all(re.fullmatch('[a-f0-9]{64}', r[k]) for k in ('state8','actions','terminal','physics')), 'Fingerprints')
    first, ft, s = r['first'], r['first_t'], r['score']
    require(first in ('A','B','other','none') and (ft is None) == (first == 'none') and
            (ft is None or type(ft) is int and 3 <= ft <= 235), 'Stable choice')
    require(first != letter or ft == s['grasp_first'], 'Requested-object identity')
    require(s['strict'] == (s['goal_maintained'] and not s['contact_steps']), 'Terminal inconsistency')
    time = s['strict_first']
    require((time is None or type(time) is int and 10 <= time <= 235) and
            s['followed'] == (time is not None and time <= 215) and
            (type(s['strict20']) is bool if s['followed'] else s['strict20'] is None), 'Follow-up')
    obj, = r['motion']['targets']
    flags = target_summary(obj, 235)
    require((s['grasp_first'] is not None) == ('grasp' in flags) and
            (not obj['attempts'] or s['grasp_first'] == obj['attempts'][0]['grasp']), 'Grasp mismatch')
    out = [first, s['strict'], s['other_run3'], s['followed'], s['strict20'], time is not None and not s['strict'],
           s['goal_maintained'] and bool(s['contact_steps']),
           *[name in flags for name in DEV_FIELDS[7:-1]], r['partner_terminal']]
    require(len(out) == len(DEV_FIELDS) and all(type(v) is bool for j,v in enumerate(out) if j not in (0,4)),
            'Invalid flags')
    return out


def clean_results(folder, starts):
    rows = lines(folder / 'clean.jsonl')
    rep = read(folder / 'replay.json')
    require(rep['model_id'] == 'external_local' and len(rows) == len(rep['replays']) == 20 and
            all(rep[k] == 20 for k in ('n_replayed','n_passed','n_terminal_state_exact')), 'Sentinel coverage')
    projected = []
    for expected, r, cpu in zip(clean_sentinel(), rows, rep['replays'], strict=True):
        uid = expected['episode_id']
        require(uid == r['episode_id'] == cpu['episode_id'] and
                all(r[k] == expected[k] for k in ('suite','seed','init_index','task_uid','task_name','probe',
                                                   'primary_targets','pair_group_id','instruction')) and
                r['score']['horizon'] == expected['max_steps'] and r['cpu_terminal_state_exact'] is True and
                r['cpu_replay_passed'] is True and all(cpu[k] is True for k in
                ('passed','handover_match','score_match','terminal_state_exact')) and
                receipt(expected, r) == cpu['motion_sha256'], 'Unverified clean episode')
        require(starts.setdefault(uid, r['handover_state_sha256']) == r['handover_state_sha256'], 'Clean handover')
        require(type(r['score']['strict']) is bool, 'Sentinel score')
        projected.append(r['score']['strict'])
    return projected


def check(folder, weights, refs, state_ids, starts):
    meta = read(folder / 'run.json')
    key = (meta['arm'], meta['seed'], meta['step'])
    w = weights[key]
    iface = dict(INTERFACE, name='SmolVLA-dev-'+key[0][:2], revision=w)
    require(meta['schema'] == 'dev-factor-rollout-v1' and meta['corpus'] == CORPUS and meta['weights'] == w and
            meta['adapter'] == dict(interface=iface, file_sha256=digest_file(HERE/'factor_policy.py')), 'Wrong policy')
    for k, name in [('dev','dev.jsonl'), ('clean','clean.jsonl'), ('replay','replay.json')]:
        require(digest_file(folder/name) == meta[k], 'Ledger changed')
    dev = [metrics(r, target, refs, state_ids) for r,target in
           zip(lines(folder/'dev.jsonl'), dev_keys(key[0]), strict=True)]
    clean = clean_results(folder, starts)
    return dict(key=list(key), run=digest_file(folder/'run.json'), weights=w, dev=dev, clean=clean)


def folder_name(key):
    return '-'.join(map(str,key))


def perform(training, root, key=None):
    weights = bindings(read(training))
    refs, starts, state_ids = baseline(), {}, {}
    doc = read(HERE/'dev_corpus.json')
    require(digest_file(HERE/'dev_corpus.json') == CORPUS, 'Corpus ID')
    for r in doc['rows']:
        state_ids[tuple(r['key'][:2])] = r['state8']
    results = []
    for k in run_keys() if key is None else [key]:
        outcome = check(root/folder_name(k), weights, refs, state_ids, starts)
        require(tuple(outcome['key']) == k, 'Swapped directory')
        results.append(outcome)
    require(len(starts) == 20 and len(state_ids) == 90, 'Incomplete starts')
    return dict(schema='dev-factor-projection-v1', training_sha256=digest_file(training),
                fields=list(DEV_FIELDS), rows=results)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--training', type=Path, required=True)
    p.add_argument('--single', nargs=3)
    p.add_argument('--out', type=Path)
    args = p.parse_args()
    k = (args.single[0], int(args.single[1]), int(args.single[2])) if args.single else None
    require((k is None) == bool(args.out), 'Only publish complete projection')
    result = perform(args.training, args.root, k)
    if args.out:
        write(args.out, result)
    print('VERIFIED', len(result['rows']), sum(len(r['dev'])+len(r['clean']) for r in result['rows']))
