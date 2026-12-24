"""Project archived Core events privately, then rebuild all reported counts without raw traces."""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2] / 'scripts'), str(HERE.parent / 'codex-024-b3')]
import audit_expansion as a
import vla_diag_stages as s
from vla_diag_stages import need

LEDGER = 'b569678945fcdd2394b6f960a8ba5600da74ed03ca13ebea263a59403e89bf4f'
MODELS = (*a.BASE, *a.SHARDS)
C3, C5 = 'C3b_grasp_slip', 'C5b_subgoal_interrupt'
CHOICES = ('none', 'requested_set', 'other_or_multiple')
EXTRA = {C3: ('c3b_trigger_step', 'c3b_confirmed_drop', 'c3b_regrasp_after_drop', 'c3b_relift_after_drop'),
         C5: ('c5b_trigger_step', 'c5b_sg1_undo', 'c5b_recontact_loopback')}
ARCHIVE = a.HERE / 'ten_policy'
SCHEMA = 'core-firsts-private-projection-v1'
# First recorded by 05b, not a historical precommitment to the events.
PROJECTION_SHA = 'b6b4188844a5d9bbab663e87510b3f5053bec2e80c8693a74ee1cf3619e2834e'


def sources():
    path = ARCHIVE / 'ledger.json'
    need(a.sha(path) == LEDGER, 'Frozen score ledger drift')
    d = a.read(path)
    need(d['manifest_sha256'] == a.MANIFEST_HASH and set(d['models']) == set(MODELS), 'Frozen policy set')
    return a.specs()[0], d['models']


def card_for(mid, record):
    card = a.frozen_card(mid) if mid in a.BASE else a.read(ARCHIVE / f'diagnostic_card_{mid}.json')
    digest = a.dc.canonical_json_sha256({k: v for k, v in card.items() if k != 'card_sha256'})
    need(card['model_id'] == mid and card['card_sha256'] == record['card_sha256'] == digest, 'Card drift')
    return card


def pack(r):
    event = s.observe(r)
    x, e = r['score'], r['probe_events']
    return [x['touch_first'], x['grasp_first'], x['goal_first'], x['strict_first'], e['first_grasp_step'],
            CHOICES.index(event['choice']), x['goal_maintained'], bool(x['terminal_contact_steps']), x['strict20'],
            *(e[k] for k in EXTRA.get(r['probe'], ()))]


def unpack(v, ep, bit):
    probe = ep['probe']
    extra = EXTRA.get(probe, ())
    need(bit in ('0', '1') and isinstance(v, list) and len(v) == 9+len(extra), 'Event layout')
    need(type(v[5]) is int and 0 <= v[5] < len(CHOICES), 'Choice')
    strict = bit == '1'
    event = s.ordered(ep['max_steps'], len(ep['primary_targets']), *v[:5], CHOICES[v[5]], strict, *v[6:9])
    pe = dict(zip(extra, v[9:], strict=True))
    if probe == C3:
        pe['c3b_triggered'] = pe['c3b_trigger_step'] is not None
    elif probe == C5:
        pe['c5b_sg1_reached'] = pe['c5b_trigger_step'] is not None
        pe['c5b_loopback_or_undo'] = pe['c5b_sg1_undo'] or pe['c5b_recontact_loopback']
    return event, dict(probe_events=pe, score=dict(horizon=ep['max_steps'], strict=strict))


def extract(base, step):
    core, ledger = sources()
    out = dict(schema=SCHEMA, ledger_sha256=LEDGER, manifest_sha256=a.MANIFEST_HASH, models={})
    for mid, record in ledger.items():
        root = base if mid in a.BASE else a.extension_root(step, mid)
        gate = root / f'gate03_{mid}.json'
        need(a.sha(gate) == record['gate_sha256'], 'Gate binding')
        a.validate_gate(mid, a.read(gate))
        files = sorted(root.glob(f'episodes_{mid}_shard*.jsonl'))
        if mid in a.BASE:
            rows = [json.loads(line) for p in files for line in p.read_bytes().splitlines()]
        else:
            rows = a.read_shards(root, mid, core, False, a.sha(gate))
        keys = {r['episode_id']: r for r in rows}
        need(len(keys) == len(rows), 'Duplicate episode')
        packed = []
        for ep, bit in zip(core, record['core'], strict=True):
            if bit == '-':
                packed.append(None)
                continue
            r = keys.pop(ep['episode_id'])
            a.validate_row(r, ep, mid)
            v = pack(r)
            need(s.observe(r) == unpack(v, ep, bit)[0], 'Private projection mismatch')
            packed.append(v)
        need(not keys, 'Unexpected episode')
        for p, fn in ((C3, s.slip), (C5, s.interrupted)):
            fn([r for r in rows if r['probe'] == p])  # also verify redundant private event flags
        fileset = {p.name: a.sha(p) for p in files}
        out['models'][mid] = dict(shards=len(fileset), shards_sha256=a.dc.canonical_json_sha256(fileset),
                                  rows=packed)
    return out


def crosscheck(card, per_probe, rows):
    old = card['failure_stage_attribution']
    clean = old['clean_s0_funnel']
    now = per_probe['s0']
    retention = clean['post_first_strict_20step_retention']
    need((now['ordered_firsts']['touched']['k'], now['ordered_firsts']['bilateral3_given_touch']['k'],
          now['goal_ever'], now['strict20_given_followed']['k'], now['strict20_given_followed']['n']) ==
         (clean['far_routing_touch']['k'], clean['near_grasp_bilateral3']['k'], clean['transport_goal_reached']['k'],
          retention['k_strict20'], retention['n_followed']), 'Clean event parity')
    drop, ref = s.slip(rows[C3]), old['dynamic_slip_recovery_c3b']
    need((drop['n'], drop['confirmed_given_trigger']['n'], drop['confirmed_given_trigger']['k'],
          drop['regrasp_given_confirmed']['k'], drop['relift_given_regrasp']['k'], drop['strict_given_confirmed']['k']) ==
         (40, ref['triggered']['k'], ref['confirmed_drop']['k'], ref['regrasp_given_confirmed_drop']['k'],
          ref['relift_given_confirmed_drop']['k'], ref['strict_complete_given_confirmed_drop']['k']), 'C3b parity')
    mem, ref = s.interrupted(rows[C5]), old['multi_subgoal_progress_c5b']
    reached_ok = sum(r['score']['strict'] and r['probe_events']['c5b_sg1_reached'] for r in rows[C5])
    need((mem['n'], mem['n']-mem['not_reached'], mem['either_given_visible']['k'], reached_ok) ==
         (25, ref['subgoal1_reached']['k'], ref['loopback_or_undo_given_sg1']['k'],
          ref['subgoal2_strict_given_sg1']['k']), 'C5b parity')
    return drop, mem


def summarize(doc):
    core, ledger = sources()
    need(doc['schema'] == SCHEMA and doc['ledger_sha256'] == LEDGER and doc['manifest_sha256'] == a.MANIFEST_HASH
         and doc['models'].keys() == ledger.keys(), 'Archive identity')
    out = dict(schema='core-ordered-event-audit-v1', new_rollouts=0, official=False, observed=0,
               projection_sha256=a.dc.canonical_json_sha256(doc), models={})
    contracts = a.contracts()['models']
    for mid, record in ledger.items():
        card = card_for(mid, record)
        expected = {e['episode_id'] for e in a.applicable(core, contracts[mid])}
        events, rows = defaultdict(list), defaultdict(list)
        for ep, bit, v in zip(core, record['core'], doc['models'][mid]['rows'], strict=True):
            need((bit == '-') == (v is None) == (ep['episode_id'] not in expected), 'NC mismatch')
            if v is not None:
                ev, r = unpack(v, ep, bit)
                events[ep['probe']].append(ev)
                rows[ep['probe']].append(r)
        results = {p: s.stages(items) for p, items in events.items()}
        for p, summary in card['probes'].items():
            if summary['status'] == 'NC':
                need(p not in results and not summary['n_episodes'], 'NC status')
                continue
            need((len(events[p]), results[p]['strict']['k']) == (summary['n_episodes'], summary['k_strict']),
                 'Probe totals')
        drop, mem = crosscheck(card, results, rows)
        out['observed'] += len(expected)
        out['models'][mid] = {p: results.get(p, {'status': 'NC'}) for p in ('s0', 'C2_rebind')}
        out['models'][mid].update(recovery=drop, interruption=mem, observed=len(expected))
    need(out['observed'] == 5255, 'Archived coverage')
    return out


def failure_counts(models, probe):
    items = [m[probe] for m in models.values() if m[probe].get('status') != 'NC']
    return (sum(d['n'] for d in items), sum(d['n'] - d['strict']['k'] for d in items),
            sum(d['strict_streak_then_terminal_loss'] for d in items),
            sum(d['strict20_then_terminal_loss'] for d in items),
            sum(d['goal_maintained_with_terminal_contact'] for d in items))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--private', type=Path, nargs=2, metavar=('BASE', 'STEP08'))
    parser.add_argument('--projection', type=Path, default=HERE / 'core_firsts.json')
    parser.add_argument('--write-summary', action='store_true')
    args = parser.parse_args()
    if args.private:
        doc = extract(*args.private)
        summarize(doc)  # never write a projection on failed checks
        with args.projection.open('x', encoding='utf8', newline='\n') as f:
            json.dump(doc, f, separators=(',', ':'), sort_keys=True, allow_nan=False)
            f.write('\n')
        return
    need(a.sha(args.projection) == PROJECTION_SHA, 'Public event projection drift')
    result = summarize(a.read(args.projection))
    path = HERE / 'core_firsts_summary.json'
    if args.write_summary:
        with path.open('x', encoding='utf8', newline='\n') as f:
            json.dump(result, f, sort_keys=True, allow_nan=False, indent=2)
            f.write('\n')
    need(result == a.read(path), 'Summary mismatch')
    print('Rebuilt', result['observed'], 'archived episodes, 0 new rollouts; not a new replay.')
    for p in ('s0', 'C2_rebind'):
        print(p, 'n, failures, first strict then lost, strict20 then lost, terminal goal with contact:',
              failure_counts(result['models'], p))
    print('model | s0 lost/failures | C2 lost/failures | C3b strict after relift | C5b strict after undo/return')
    for m, r in result['models'].items():
        def lost(d):
            return ('NC' if d.get('status') == 'NC' else
                    f"{d['strict_streak_then_terminal_loss']}/{d['n'] - d['strict']['k']}")
        def pair(d):
            return f"{d['k']}/{d['n']}" if d['n'] else 'unobserved'
        print(m, lost(r['s0']), lost(r['C2_rebind']), pair(r['recovery']['strict_given_relift']),
              pair(r['interruption']['strict_given_either']), sep=' | ')


if __name__ == '__main__':
    main()
