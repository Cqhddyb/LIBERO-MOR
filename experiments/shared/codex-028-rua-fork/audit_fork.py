"""Reconcile private traces on the runner; rebuild summaries on any machine from the public ledger."""
from __future__ import annotations

from collections import Counter
import json
import math
from pathlib import Path
import re
import sys

import numpy as np

from routing import (HERE, MENU_SHA, PROMPT_SHA, TICKS, TOOLS, grid, other, packet, queries, require, sha)
from run_fork import check_actions, PINS, pi_worker


def read(p):
    return json.loads(p.read_bytes())


def digest(x):
    return bool(re.fullmatch('[0-9a-f]{64}', x))


def private_row(path, site):
    pair = read(path/'pair.json')
    calls = read(path/'calls.json')
    for role, r in pair.items():
        dest = path/role
        before = read(dest/'gpu.json')
        require(before == read(dest/'cpu.json') and all(r[k] == v for k, v in before.items()), 'CPU parity')
        with np.load(dest/'actions.npz', allow_pickle=False) as z:
            checks = check_actions(site, r, z['raw'], z['executed'])
            require(all(r[k] == v for k, v in checks.items()), 'Trace changed')
        n = site['t']//5
        require(read(dest/'skills.json') == [site['base']]*n + [r['skill']]*(TICKS//5-n), 'Wrong skill sequence')
        rgb = np.load(dest/'rgb.npy', allow_pickle=False)
        require(sha(rgb.tobytes()) == r['rgb'], 'Image changed')
        for c in calls:
            require(sha(packet(rgb, c['q'], c['mirror'], c['gray'])) == c['input_sha'], 'Decision input')
        for s in r['scores'].values():
            for k in list(s):
                if k not in ('strict', 'strict_first', 'followed', 'strict20', 'other_run3', 'grasp_first', 'horizon'):
                    del s[k]
        r['events'].pop('first_grasp_instance', None)
    return dict(**pair, calls=calls)


def export(root3, root4):
    roots = {3: root3, 4: root4}
    workers = read(root3/'workers.json')
    require(workers == read(root4/'workers.json'), 'Workers differ')
    sites = grid()
    for idx, root in roots.items():
        require({p.name for p in root.iterdir() if p.is_dir()} == {k for k, s in sites.items() if s['idx'] == idx},
                'Incomplete source')
    pairs = {k: private_row(roots[s['idx']]/k, s) for k, s in sites.items()}
    doc = dict(track='fork_lockstep_dev', formal_n=0, workers=workers, pairs=pairs)
    doc['summary'] = summarize(doc)
    return doc


def truth(spot, q, mirror):
    if q in ('plate', 'stove'):
        return q.upper()
    if q in ('left', 'right'):
        a, b = spot['columns']
        if abs(a-b) < 16:
            return None
        return 'PLATE' if ((a < b) ^ mirror ^ (q == 'right')) else 'STOVE'
    require(q in ('hold_plate', 'hold_stove') and not mirror, 'Invalid request')
    return 'PLATE' if ((spot['contact'] == [3]*3) == (q == 'hold_plate')) else 'STOVE'


def bind(bit, q):
    if bit == 'REJECT':
        return bit
    if q in ('left', 'right'):
        return bit if q == 'left' else other(bit)
    return 'PLATE' if (bit == 'YES') == (q == 'hold_plate') else 'STOVE'


def check_pair(site, pair, seen):
    a, b = pair['online'], pair['opposite']
    require(b['skill'] == other(a['skill']) and all(a[k] == b[k] for k in
            ('spot', 'prefix', 'raw_prefix', 'rgb', 'handover')), 'Branch mismatch')
    spot = a['spot']
    require(digest(spot['state']) and len(spot['contact']) == 3 and all(x in range(4) for x in spot['contact']),
            'Bad spot')
    if site['case'] == 'spatial':
        require(len(spot['columns']) == 2 and all(0 <= v < 256 for v in spot['columns']), 'Screen geometry')
    for r in (a, b):
        require(r['cpu_exact'] is True and r['same_device'] is True and set(r['scores']) == set(TOOLS) and
                all(digest(r[k]) for k in ('prefix', 'raw_prefix', 'rgb', 'handover', 'raw', 'executed',
                                           'terminal', 'trace_sha')), 'Missing evidence')
        for s in r['scores'].values():
            require(s['horizon'] == TICKS and all(type(s[k]) is bool for k in ('strict', 'other_run3', 'followed'))
                    and s['followed'] == (s['strict_first'] is not None and s['strict_first']+20 <= TICKS)
                    and (type(s['strict20']) is bool if s['followed'] else s['strict20'] is None), 'Score')
        if site['case'] == 'slip':
            e = r['events']
            require(e['c3b_triggered'] >= e['c3b_confirmed_drop'] >= e['c3b_regrasp_after_drop']
                    >= e['c3b_relift_after_drop'] and e['c3b_triggered'] == (e['c3b_trigger_step'] is not None),
                    'Slip event order')
    calls = pair['calls']
    table = {(c['q'], c['mirror'], c['gray']): c['answer'] for c in calls}
    require(set(table) == set(queries(site['case'])) and len(table) == len(calls) and
            next(iter(table)) == (site['primary'], False, False), 'Missing or extra queries')
    for c in calls:
        label = c['answer']
        legal = ('YES', 'NO') if c['q'] == 'grip' else TOOLS
        require(label in (*legal, 'REJECT') and 0 < c['ms'] < math.inf and digest(c['reply_sha']) and
                digest(c['input_sha']) and (label == 'REJECT' or c['reply_sha'] == sha(label.encode())), 'Reply')
        if c['gray']:
            blank = np.zeros((2, 256, 256, 3), np.uint8)
            require(c['input_sha'] == sha(packet(blank, c['q'], c['mirror'], True)), 'Gray input')
        require(seen.setdefault(c['input_sha'], c['reply_sha']) == c['reply_sha'], 'Nondeterministic VLM')
    first = calls[0]['answer']
    require(a['skill'] == (first if first in TOOLS else site['base']), 'Not executing the online choice')
    return table


def evaluate(site, pair, table, q, mirror):
    a = pair['online']
    gold = truth(a['spot'], q, mirror)
    if gold is None:
        return None
    by_tool = {r['skill']: r['scores'][gold] for r in (a, pair['opposite'])}
    base = site['base']
    choices = dict(direct=table[q, mirror, False], gray=table[q, mirror, True], keep=base,
                   switch=other(base), named_skill=gold)
    if q not in ('plate', 'stove'):
        for k, gray in (('factored', False), ('factored_gray', True)):
            choices[k] = bind(table['where' if site['case'] == 'spatial' else 'grip', mirror, gray], q)
    scores = {k: by_tool[v if v in TOOLS else base] for k, v in choices.items()}
    return dict(gold=gold, choices=choices, scores=scores,
                reachable=any(s['strict'] for s in by_tool.values()),
                discriminates=by_tool['PLATE']['strict'] != by_tool['STOVE']['strict'])


def aggregate(rows):
    good = [r for r in rows if r is not None]
    def tally(test):
        return sum(bool(test(r)) for r in good)
    def win(r, k):
        return r['scores'][k]['strict']
    report = dict(requests=len(rows), n=len(good), any_success=tally(lambda r: r['reachable']),
                  different_outcomes=tally(lambda r: r['discriminates']),
                  changed_vs_gray=tally(lambda r: r['choices']['direct'] != r['choices']['gray']),
                  wrong_choice_recoverable=tally(lambda r: not win(r, 'direct') and win(r, 'named_skill')
                                                  and r['choices']['direct'] != r['gold']),
                  correct_choice_failed=tally(lambda r: not win(r, 'direct') and r['choices']['direct'] == r['gold']),
                  unique=tally(lambda r: win(r, 'direct') and not win(r, 'gray') and not win(r, 'keep')
                               and r['choices']['direct'] == r['gold']))
    for k in good[0]['choices'] if good else ():
        report[k] = dict(correct=tally(lambda r: r['choices'][k] == r['gold']),
                         invalid=tally(lambda r: r['choices'][k] == 'REJECT'), strict=tally(lambda r: win(r, k)),
                         gained=tally(lambda r: win(r, k) and not win(r, 'keep')),
                         lost=tally(lambda r: not win(r, k) and win(r, 'keep')),
                         strict20=tally(lambda r: r['scores'][k]['strict20']),
                         followed=tally(lambda r: r['scores'][k]['followed']),
                         other_run3=tally(lambda r: r['scores'][k]['other_run3']))
    return report


def summarize(doc):
    sites = grid()
    w = doc['workers']
    require(doc['track'] == 'fork_lockstep_dev' and doc['formal_n'] == 0 and set(sites) == set(doc['pairs'])
            and w['pi']['weights'] == pi_worker.WEIGHTS and w['pi']['horizon'] == 5
            and w['vlm']['revision'] == PINS['qwen']['revision'] and not w['vlm']['simulator_imported']
            and w['vlm']['prompt_sha256'] == PROMPT_SHA and w['menu'] == MENU_SHA, 'Not this protocol')
    seen, tables, primary, slip = {}, {}, {}, {}
    groups = {k: [] for k in ('spatial', 'grip', 'spatial_grid', 'grip_grid', 'literal')}
    laws = Counter()
    for key, site in sites.items():
        pair = doc['pairs'][key]
        table = tables[key] = check_pair(site, pair, seen)
        a = pair['online']
        family = 'spatial' if site['case'] == 'spatial' else 'grip'
        live = evaluate(site, pair, table, site['primary'], False)
        groups[family].append(live)
        primary[key] = None if live is None else dict(gold=live['gold'], chosen=a['skill'],
            result=live['scores']['direct']['strict'], opposite=pair['opposite']['scores'][live['gold']]['strict'],
            original=live['scores']['keep']['strict'], gray=live['scores']['gray']['strict'])
        for q, m, g in table:
            if not g and q not in ('where', 'grip'):
                target = 'literal' if q in ('plate', 'stove') else family+'_grid'
                groups[target].append(evaluate(site, pair, table, q, m))
        def reversal(q1, m1, q2, m2):
            return {table[q1, m1, False], table[q2, m2, False]} == set(TOOLS)
        if family == 'spatial':
            laws['mirror_flips_of_8'] += sum(reversal(q, False, q, True) for q in ('left', 'right'))
            laws['side_flips_of_8'] += sum(reversal('left', m, 'right', m) for m in (False, True))
        else:
            laws['rule_flips_of_8'] += reversal('hold_plate', False, 'hold_stove', False)
            mask = a['spot']['contact']
            state = 'gripped' if mask == [3]*3 else ('clear' if mask == [0]*3 else 'partial')
            laws[site['case']+'_'+state] += 1
            if site['case'] == 'slip':
                clean = key.removesuffix('slip')+'clean'
                before = doc['pairs'][clean]['online']
                changed = (before['spot']['contact'] == [3]*3) != (mask == [3]*3)
                laws['state_changed_pairs_of_4'] += changed
                if changed:
                    laws['choices_changed_given_state_change'] += sum(
                        {table[q, False, False], tables[clean][q, False, False]} == set(TOOLS)
                        for q in ('hold_plate', 'hold_stove'))
                slip[key] = {role: pair[role]['events'] for role in ('online', 'opposite')}
    metrics = {k: aggregate(v) for k, v in groups.items()}
    advance = {k: bool(d['unique'] and d['direct']['strict'] > max(d['gray']['strict'], d['keep']['strict']))
               for k, d in metrics.items() if k in ('spatial', 'grip')}
    return dict(physical=24, online=12, queries=sum(map(len, tables.values())),
                invalid=sum(x == 'REJECT' for t in tables.values() for x in t.values()),
                metrics=metrics, behavior=dict(laws), primary=primary, slip=slip, development_signal=advance)


if __name__ == '__main__':
    if len(sys.argv) == 4:
        result = export(Path(sys.argv[1]), Path(sys.argv[2]))
        with Path(sys.argv[3]).open('x', encoding='utf8', newline='\n') as f:
            json.dump(result, f, sort_keys=True, indent=2, allow_nan=False)
            f.write('\n')
    else:
        result = read(HERE/'fork.json')
    summary = summarize(result)
    require(summary == result['summary'], 'Summary drift')
    for k, v in summary['metrics'].items():
        print(k, v['n'], {m: (v[m]['correct'], v[m]['strict']) for m in ('direct','gray','keep','named_skill','factored') if m in v})
    print(summary['behavior'], summary['development_signal'])
