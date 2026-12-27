"""Build trusted comparison inputs only after independent receipt validators pass."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
from itertools import combinations
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
for sibling in ('codex-111-rua-cross-object-practice', 'codex-112-rua-hybrid-parity'):
    sys.path.insert(0, str(HERE.parent/sibling))
import card111 as experiment
import card112 as control
from parity112 import parents, schedule, MASK, PROFILE
from freeze111 import source, parent, encode, live, need, write
from vla_diag_rua_tracks import VERSION, compare, digest, panel, validate

TOOL = digest([live.pc.VERSION, live.JAW, live.PROMPTS, live.TICKS])
MODEL = {'031': digest(['qwen3-vl-2b', live.wire.PIN]), '100': digest(['qwen3-vl-8b', parent.PIN])}


def condition(i):
    case = parent.PLAN[i]
    trial = case.trial
    return digest([trial.scene_id, trial.scene.start(case.init)['start_id'], case.order, case.switch,
                   case.goal, 'hold-221-240' if case.fault else 'normal'])


def group(phase, roster, cells, *, system='100', source_pin=None, feedback='none', examples=0, arm=None):
    tape = phase == 'replay'
    suffix = phase == 'suffix'
    runtime = 'software-egl-replay' if tape else ('cpu-local-8b' if system == '100' else 'gpu-local-2b')
    obj = dict(version=VERSION, phase=phase, policy=None if tape else MODEL[system],
               panel=panel(condition(i) for i in roster), cells=cells,
               caller=['continuous_commands'] if tape else ['front_rgb','history','language','opening','wrist_rgb'],
               tools=['none'] if tape else ['frozen_rgbd_estimates','proprio'],
               tool_pin=digest([PROFILE, MASK]) if tape else TOOL,
               control=('delegated_osc' if arm.startswith('hybrid') else 'direct_osc') if tape else 'pose_skills',
               judge=digest(['atlas-contact-terminal-v1', live.pc.N, 'verified-independent-replay']),
               privileged=False, start=240 if suffix else 0, ticks=live.pc.N, hz=20, clock='lockstep',
               max_new_tokens=0 if tape else 12,
               decision_ticks=[] if tape else list(live.TICKS[2:] if suffix else live.TICKS),
               practice=source_pin, examples=examples, feedback=feedback,
               cache='no_inference' if tape else ('fresh' if system == '100' else 'identical_request'),
               sensor_cache='frame' if tape and arm.endswith('cache') else 'none',
               time_boundary='loop_and_final_observation' if tape else 'loop', timing_match=None, runtime=digest(runtime))
    validate(obj)
    return obj


def cell(i, r, job=None):
    decisions = r['online']['decisions']
    basis = None
    case = parent.PLAN[i]
    need((r['init'], r['goal'], r['switch'], r['fault']) == (case.init, case.goal, case.switch, case.fault),
         'cell binding changed')
    if job is not None:
        need(job['parent'] == case.key and job['key'] == r['key'] and
             job['prefix'] == r['physical']['prefixes']['240'] and all(d['reused'] for d in decisions[:2]),
             'wrong conditional case')
        basis = digest([job['parent'], job['prefix'], job['queries']])
        decisions = decisions[2:]
    return dict(id=condition(i), key=r['key'], basis=basis, fresh=sum(not d['reused'] for d in decisions),
                reused=sum(d['reused'] for d in decisions))


def build():
    dev, rest = source.source()   # verify the complete 100 card, including the reference comparison
    old = [r for name in ('dev','rest') for r in parent.release_forks.inputs(name)[0]]
    current = dev+rest
    need(len(parent.PLAN) == len(old) == len(current) == 40, 'roster size')
    need(all(a['online']['decisions'][0]['reply']['query'] == b['online']['decisions'][0]['reply']['query']
             for a, b in zip(old, current)), 'initial policy packet mismatch')
    result = {k: group('episode', range(40), [cell(i, r) for i, r in enumerate(rows)], system=k)
              for k, rows in [('031', old), ('100', current)]}
    for name, module, labels, start in [('107', experiment.prior, source.ARMS, 8),
                                        ('111', experiment, experiment.frozen.CONDITIONS, 16)]:
        card = module.check()
        roster = module.frozen.checked()[0]
        ledger = json.loads(gzip.decompress((module.HERE/'branches.json.gz').read_bytes()))
        need(card['ledger'] == live.sha(encode(ledger)+b'\n'), 'branch ledger drift')
        for label in labels:
            cells, notes = [], []
            for j, record in zip(roster['jobs'], ledger['records'], strict=True):
                if j.get('condition', j['arm']) != label:
                    continue
                i = j['index']
                cells.append(cell(i, record['row'], j))
                # Bind the source IDs per target, not the feedback-bearing note digest.
                keys = roster['notes'][j['arm']].get('source', roster['practice'])
                notes.append((condition(i), keys))
            examples = len(notes[0][1])
            need(all(len(s) == examples for _,s in notes), 'unequal practice size')
            result[name+'_'+label] = group('suffix', range(start, 40), cells, source_pin=digest(sorted(notes)),
                                           feedback=label.split('_')[-1], examples=examples)
    checked = control.check()
    rows = parents()
    for arm in checked['arms']:
        cells = [dict(id=condition(job['index']), key=job['key'], basis=digest([job['parent'],
                      rows[job['index']]['physical']['requested']]), fresh=0, reused=0)
                 for job in schedule(rows) if job['arm'] == arm]
        result['112_'+arm] = group('replay', range(8), cells, arm=arm)
    return result


def report(groups):
    pairs = {a+' / '+b: compare(groups[a],groups[b]) for a,b in combinations(sorted(groups), 2)}
    counts = Counter(v['scope'] for v in pairs.values())
    need(len(groups) == 12 and len(pairs) == 66, 'missing evidence group')
    return dict(version=VERSION, profiles=digest(groups), scopes=dict(counts), comparisons=pairs,
                policy_latency_pairs=sum(p['compare_policy_latency'] for p in pairs.values()),
                registered_rankings=0, new_tasks=0, new_inference=0)


def check(export=False):
    groups = build()
    result = report(groups)
    for path, data in [('profiles.json', groups), ('card.json', result)]:
        if export:
            write(HERE/path, data)
        need((HERE/path).read_bytes().replace(b'\r\n',b'\n') == encode(data)+b'\n', 'published profile drift')
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--export', action='store_true')
    r = check(p.parse_args().export)
    print('113 |', r['scopes'], '| policy latency pairs', r['policy_latency_pairs'])
