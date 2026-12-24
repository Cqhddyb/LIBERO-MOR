"""Descriptive, matched changes. No causal labels, composite score, or inferred missing events."""
from __future__ import annotations

from collections import Counter, defaultdict
import hashlib
import json
import re

import vla_diag as core
from vla_diag_stages import fraction, need, observe, stage_report


def verified(root):
    card = core.rebuild(root)
    need(card == json.loads((root/'card.json').read_bytes()), 'Card mismatch')
    raw = (root/'episodes.jsonl').read_bytes()
    need(hashlib.sha256(raw).hexdigest() == card['provenance']['ledger_sha256'], 'Ledger changed')
    rows = [json.loads(line) for line in raw.splitlines()]
    stage_report(rows,card)  # require complete event chains, not just matching marginal totals
    for r in rows:
        need(type(r['score']['other_run3']) is bool and
             re.fullmatch('[0-9a-f]{64}',r['handover_state_sha256']), 'Missing evidence')
    return card,rows


def paired(bits):
    c = Counter(bits)
    kept, lost, gained, neither = c[True,True], c[True,False], c[False,True], c[False,False]
    n = sum(c.values())
    need(kept+lost+gained+neither==n, 'Unscored paired outcome')
    return dict(n=n, both=kept, before_only=lost, after_only=gained, neither=neither,
                before=fraction(kept+lost,n), after=fraction(kept+gained,n),
                delta=(gained-lost)/n if n else None)


def outcomes(rows):
    strict = paired((x['strict'],y['strict']) for x,y in rows)
    return dict(strict=strict, gained_given_previous_failure=fraction(strict['after_only'],
                strict['after_only']+strict['neither']), lost_given_previous_success=fraction(strict['before_only'],
                strict['before_only']+strict['both']), other_run3=paired((x['other'],y['other']) for x,y in rows),
                ever_strict=paired((x['ever'],y['ever']) for x,y in rows),
                loss_after_strict_all=paired((x['lost'],y['lost']) for x,y in rows),
                retained_given_both_ever_strict=paired((x['strict'],y['strict']) for x,y in rows
                                                       if x['ever'] and y['ever']),
                retained_given_both_strict20=paired((x['strict'],y['strict']) for x,y in rows
                                                    if x['strict20'] and y['strict20']),
                terminal_goal_with_contact=paired((x['endpoint_contact'],y['endpoint_contact']) for x,y in rows),
                requested_first=paired((x['choice']=='requested_set',y['choice']=='requested_set') for x,y in rows))


def coverage(clean):
    tasks = defaultdict(list)
    for a,b in clean:
        tasks[a['task']].append((a['strict'],b['strict']))
    need(len(tasks)==20 and all(len(v)==5 for v in tasks.values()), 'Incomplete clean panel')
    totals = {task:[sum(x) for x in zip(*bit_pairs)] for task,bit_pairs in tasks.items()}
    return dict(clean_initial_states_per_task=5, hits_before_after=totals,
                tasks_with_at_least={str(k):paired((a>=k,b>=k) for a,b in totals.values()) for k in range(1,6)})


def crossed(probe, clean):
    # Per probe only. A clean request can anchor several interventions; never pool these cells.
    def label(pair):
        return ''.join('1' if r['strict'] else '0' for r in pair)
    cells = Counter((label(p),label(clean[p[0]['group']])) for p in probe)
    states = ('00','01','10','11')
    return {p:{c:cells[p,c] for c in states} for p in states}


def recovery(rows):
    same = [(x,y) for x,y in rows if x['confirmed'] and y['confirmed']]
    result = dict(triggered=paired((x['trigger'],y['trigger']) for x,y in rows),
                  confirmed=paired((x['confirmed'],y['confirmed']) for x,y in rows),
                  given_both_confirmed={k:paired((x[k],y[k]) for x,y in same)
                                        for k in ('regrasp','relift','strict')})
    for j,side in enumerate(('before','after')):
        dropped = [pair[j] for pair in rows if pair[j]['confirmed']]
        result[side+'_strict_given_own_confirmed'] = fraction(sum(r['strict'] for r in dropped),len(dropped))
    return result


def event(row):
    rec = observe(row)
    rec.update(ever=rec['strict'] or rec['lost'], other=row['score']['other_run3'], task=row['task_uid'],
               group=row['pair_group_id'])
    if row['probe']=='C3b_grasp_slip':
        e = row['probe_events']
        rec.update(trigger=e['c3b_triggered'], confirmed=e['c3b_confirmed_drop'],
                   regrasp=e['c3b_regrasp_after_drop'], relift=e['c3b_relift_after_drop'])
    return rec


def compare_runs(before, after):
    return compare_panels(verified(before),verified(after))


def compare_panels(before, after):
    """Shared arithmetic for verified bundles or their validated public event projections."""
    card1,left = before
    card2,right = after
    p,q = card1['provenance'],card2['provenance']
    need(p['split']==q['split'] and p['manifest_sha256']==q['manifest_sha256'], 'Unmatched panels')
    ids = [{r['episode_id']:r for r in rows} for rows in (left,right)]
    panels = defaultdict(list)
    for uid in sorted(ids[0].keys() & ids[1].keys()):
        a,b = (d[uid] for d in ids)
        need(a['handover_state_sha256']==b['handover_state_sha256'], 'Handover mismatch: '+uid)
        panels[a['probe']].append((event(a),event(b)))
    clean = {a['group']:(a,b) for a,b in panels['s0']}
    need(len(clean)==(100 if p['split']=='core' else 1), 'Incomplete shared controls')
    probes = {}
    for name,base in card1['probes'].items():
        target = card2['probes'][name]
        rows = panels.get(name,[])
        report = probes[name] = dict(before_status=base['status'],after_status=target['status'],common=len(rows))
        if not rows:
            need('evaluated' not in (base['status'],target['status']) or 'NC' in (base['status'],target['status']),
                 'Unexpected exclusion')
            continue
        need(len(rows)==base['n_episodes']==target['n_episodes'], 'Partial probe')
        report.update(outcomes(rows))
        if name!='s0':
            report['probe_by_clean_before_after'] = crossed(rows,clean)
        if name=='C3b_grasp_slip':
            report['recovery'] = recovery(rows)
    return dict(schema='vla-diag-paired-changes-v1',official=False,split=p['split'],
                cause='not_identified_by_behavior', manifest_sha256=p['manifest_sha256'],
                before=dict(card_sha256=card1['card_sha256'],adapter=p['adapter'],nc=p['nc']),
                after=dict(card_sha256=card2['card_sha256'],adapter=q['adapter'],nc=q['nc']),
                common=sum(map(len,panels.values())), before_only=len(ids[0].keys()-ids[1].keys()),
                after_only=len(ids[1].keys()-ids[0].keys()), by_probe=probes,
                task_coverage=coverage(panels['s0']) if p['split']=='core' else None)
