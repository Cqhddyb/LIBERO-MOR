"""05g: independent matched milestone counts on the public 09b event columns."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from change_witness import PAIRS, read_events
from core_recount import PIN, canonical, fraction, manifest, require
from motion_witness import digest, recount


def milestones(doc, design):
    # Exclude any request with a target that never reached the milestone.
    recount(doc)  # check attempt boundaries, timing, interventions and event commitments first
    all_ids = set(range(len(design)))
    touch, grasp, lift, carry, path = (all_ids.copy() for _ in range(5))
    for i, targets in enumerate(doc['events']):
        for t, seq in targets:
            if t is None:
                touch.discard(i)
            if not seq:
                grasp.discard(i)
            if not any(x[1] is not None for x in seq):
                lift.discard(i)
            transported = {j for j, x in enumerate(seq) if x[2] is not None}
            cleared = {j for j, x in enumerate(seq) if x[4] is not None}
            if not transported:
                carry.discard(i)
            if transported.isdisjoint(cleared):
                path.discard(i)
    require(path <= carry <= lift <= grasp <= touch <= all_ids, 'motion nesting')
    levels = dict(missing_touch=all_ids-touch, touch=touch-grasp, grasp=grasp-lift,
                  lift=lift-carry, transport=carry-path, carried_clear=path)
    events = read_events(doc['base'])
    def rows(kind):
        return {i for i,e in enumerate(design) if (e['task_uid'], e['init_index']) in events[e['probe']][kind]}
    return levels, grasp, path, rows('strict'), rows('loss_after_strict_all')


def check(left, right, report):
    a, b = left['base'], right['base']
    require(a['handover_by_index'] == b['handover_by_index'], 'handover mismatch')
    design = manifest()
    old, grasp, path, success, _ = milestones(left, design)
    new, grasp2, path2, success2, later_loss = milestones(right, design)
    multi = {i for i,e in enumerate(design) if len(e['primary_targets']) > 1}
    def block(ids):
        groups = dict(kept=ids & success & success2, lost=(ids & success)-success2,
                      gained=(ids & success2)-success, neither=ids-success-success2)
        return {name: dict(n=len(s), before_by_after={x: {y: len(s & l & r) for y,r in new.items()}
                            for x,l in old.items()}, missing_grasp_after=fraction(s-grasp2, s),
                            lost_grasp=fraction(grasp-grasp2, s), paths_both=fraction(path & path2, s),
                            strict_then_lost_after=fraction(later_loss, s)) for name,s in groups.items()}
    expected = dict(schema='vla-diag-attempt-changes-v1', official=False, attribution='not_identified',
                    split='core', manifest_sha256=PIN, common=560, before_card_sha256=a['card_sha256'],
                    after_card_sha256=b['card_sha256'], before_motion='observed', after_motion='observed',
                    status='observed', by_probe={})
    for p in sorted({e['probe'] for e in design}):
        ids = {i for i,e in enumerate(design) if e['probe'] == p}
        probe = expected['by_probe'][p] = dict(common=len(ids), before_status='evaluated', after_status='evaluated',
            all=block(ids), single=block(ids-multi), multiple=block(ids & multi))
        require(canonical(probe) == canonical(report['by_probe'].get(p)), 'motion transition: '+p)
    require(canonical(expected) == canonical(report), 'motion transition header or coverage')
    return digest(expected)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pair', choices=[a+'-to-'+b for a,b in PAIRS])
    args = parser.parse_args()
    policies = json.loads((HERE/'policy_changes.json').read_bytes())['policies']
    left, right = args.pair.split('-to-')
    require(all(policies[k]['arm'] == k for k in (left, right)), 'motion arm')
    print(check(policies[left], policies[right], json.load(sys.stdin)))
