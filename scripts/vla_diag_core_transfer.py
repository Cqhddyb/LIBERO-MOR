"""Score complete, trusted Core runs against previously committed target exposure pairs.

This is an organizer tool, not an inference or training job. A target absent from
one audited stream is not necessarily new to a policy. No fit or OOD claim follows.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vla_diag_core_exposure as x
from vla_diag_compare import verified
from vla_diag_stages import observe
from vla_diag_supervision import need, digest

EVENTS = ('strict','requested_first')
SIDES = ('control','candidate')
BOTH = 'both_supervised'


def matrix(pairs):
    cells = Counter()
    for a,b in pairs:
        need(type(a) is type(b) is bool, 'missing event')
        cells[a,b] += 1
    both,left,right,neither = (cells[k] for k in ((True,True),(True,False),(False,True),(False,False)))
    return dict(n=sum(cells.values()),both=both,left_only=left,right_only=right,neither=neither,
                left=both+left,right=both+right,right_given_left=both/(both+left) if both+left else None)


def extract(card,rows):
    """Use only after verified() or an authenticated archive-specific reconstruction."""
    meta = card['provenance']
    need(meta['split']=='core' and len({r['episode_id'] for r in rows})==len(rows), 'wrong split or duplicates')
    expected = {e['episode_id']:e for _,_,a,b in x.roster() for e in (a,b)}
    geometry, flags = {}, {}
    for r in rows:
        uid = r['episode_id']
        if uid not in expected:
            continue
        ep = expected[uid]
        need(all(r[k]==ep[k] for k in ('suite','task_uid','probe','init_index','instruction','primary_targets',
                                       'pair_group_id','seed')) and r['score']['horizon']==ep['max_steps'],
             'request differs from registered manifest')
        geometry[uid] = x.gate.pin(r['handover_state_sha256'])
        event = observe(r)
        flags[uid] = dict(strict=event['strict'],requested_first=event['choice']=='requested_set')
    need(set(flags)==set(expected), 'missing Object results, do not zero-fill NC')
    return geometry,flags


def groups(proof,screen):
    out = defaultdict(list)
    for pair in proof['pairs']:
        out[screen['status'][pair['id']]].append(pair)
    need(sum(map(len,out.values()))==50, 'wrong denominator')
    return out


def by_event(pairs,events):
    return {k:matrix((events[p['control']][k],events[p['candidate']][k]) for p in pairs) for k in EVENTS}


def summary(pairs,events):
    sources,layouts,starts,targets = (defaultdict(list) for _ in range(4))
    for p in pairs:
        source,slot,layout = p['id'].split('-')
        sources[source].append(p)
        layouts[layout].append(p)
        starts[source,slot].append(p)
        for side in SIDES:
            targets[p[side+'_target']].append(events[p[side]])
    need(all(len(g)==2 and {p['id'].split('-')[2] for p in g}==set(x.LAYOUTS) for g in starts.values()),
         'unpaired layouts')
    def first_terminal(items):
        return matrix((r['requested_first'],r['strict']) for r in items)
    def split(parts):
        return {name:by_event(g,events) for name,g in parts.items()}
    all_four = {k:sum(all(events[p[side]][k] for p in g for side in SIDES) for g in starts.values())
                for k in EVENTS}
    return dict(pairs=by_event(pairs,events),by_source=split(sources),by_layout=split(layouts),
                first_then_strict={side:first_terminal(events[p[side]] for p in pairs) for side in SIDES},
                by_target_first_then_strict={name:first_terminal(items) for name,items in targets.items()},
                all_four=dict(starts=len(starts),**all_four))


def contrast(pairs,before,after):
    return {side:{k:matrix((before[p[side]][k],after[p[side]][k]) for p in pairs) for k in EVENTS}
            for side in SIDES}


def score(proof,pin,run,reference=None):
    card,rows = run
    adapter = card['provenance']['adapter']
    geo,events = extract(card,rows)
    screen = x.screen(proof,pin,adapter['interface'],geo)
    strata = groups(proof,screen)
    report = dict(schema='core-target-transfer-v1',evidence=pin,card=card['card_sha256'],
                  stage=proof['training']['stage'],weights=proof['training']['weights'],
                  counts=screen['counts'],outside_stage='unknown',visual_familiarity='unknown',
                  pretraining_zero_shot=None,causal_attribution=None,reference=None,
                  results={k:summary(g,events) for k,g in strata.items()})
    if reference is not None:
        old,prior = reference
        other = old['provenance']['adapter']
        revision = x.gate.pin(other['interface']['revision'])
        need(adapter['interface']['revision']!=revision and
             dict(adapter,interface=dict(adapter['interface'],revision=revision))==other,
             'only change the weights for a reference comparison')
        previous,initial = extract(old,prior)
        need(previous==geo, 'reference does not share handovers')
        report['reference'] = dict(card=old['card_sha256'],weights=revision,own_exposure='unknown',
            same_requests={k:summary(g,initial) for k,g in strata.items()},
            to_update={k:contrast(g,initial,events) for k,g in strata.items()})
    return report


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('proof',type=Path,help='pairing evidence from vla_diag_core_exposure.py')
    cli.add_argument('--pin',required=True,help='organizer commitment before scoring')
    cli.add_argument('--run',type=Path,required=True,help='full Core self-check directory')
    cli.add_argument('--reference',type=Path,help='optional same-adapter reference, not an exposure label')
    args = cli.parse_args()
    doc = json.loads(args.proof.read_bytes(),object_pairs_hook=x.gate.strict_object)
    need(digest(doc)==x.gate.pin(args.pin), 'evidence changed before scoring')
    report = score(doc,args.pin,verified(args.run),verified(args.reference) if args.reference else None)
    print(json.dumps(report,sort_keys=True,indent=2,allow_nan=False))
