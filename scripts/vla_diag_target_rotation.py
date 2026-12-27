"""Compare a fixed request across three verified, rotating target holdouts.

Pass an ordered list of (sampled-view proof, prior pin), one per independent
adaptation, and complete event maps indexed by snapshot SHA-256 and request ID.
The caller verifies the physical ledger, policy identity, reset bytes, stage
isolation and matched training design. Never treat camera visibility as proof
of recognition, absence from pretraining or the reason for a failure.
"""
from __future__ import annotations

from collections import Counter,defaultdict
from itertools import combinations

if __package__:
    from . import vla_diag_sampled_visibility as views
    from .vla_diag_supervision import Example,Stage,digest,need,paired
else:
    import vla_diag_sampled_visibility as views
    from vla_diag_supervision import Example,Stage,digest,need,paired

ROLES = ('target_held','partner_held','both_supervised')
FLAGS = ('strict','other_run3','followed','lost','endpoint_contact','grasp','lift','transport',
         'carried_clear','regrasp','partner_terminal')
CHOICES = ('requested','partner','other','none')


def roster(studies):
    """Reconstruct the union of paired requests. Never infer training from a missing pair."""
    arms,requests,groups = {},{},defaultdict(set)
    need(len(studies)==3,'three adaptations required')
    for doc,pin in studies:
        verified = views.audit(doc,pin)
        contrast = doc['contrast']
        pairs = contrast['pairs']
        need(verified['visible_pairs']==len(pairs),'unverified visible holdout')
        withheld = {r['candidate_target'] for r in pairs}
        need(len(withheld)==1 and not withheld.intersection(arms),'not a unique holdout')
        obj, = withheld
        tr = contrast['training']
        stage = Stage(stage=tr['stage'],weights=tr['weights'],evidence=digest(tr),complete=tr['complete'],
                      samples=[(Example(**r['example']),r['count']) for r in tr['samples']],expected=tr['expected'])
        need(stage.pin==verified['index'],'wrong training index')
        offered = set()
        for r in contrast['requests']:
            uid = r['id']
            item = {k:r[k] for k in (*views.target.MATCH,'target')}
            need(requests.setdefault(uid,item)==item,'changed packet, budget or request across snapshots')
            groups[tuple(item[k] for k in views.target.MATCH)].add(uid)
            offered.add(uid)
        arms[obj] = dict(stage=stage,model=tr['model'],weights=tr['weights'],budget=tr['expected'],
                         pin=pin,offered=offered)
    for field,n in [('model',1),('budget',1),('weights',3)]:
        need(len({a[field] for a in arms.values()})==n,'unmatched rotation: '+field)
    need(len({a['stage'].stage for a in arms.values()})==3,'stage identifiers must differ')
    mapping = {}
    for ids in groups.values():
        names = {requests[k]['target'] for k in ids}
        need(len(ids)==len(names)==2 and names<arms.keys(),'not a two-object packet')
        other, = set(arms)-names
        for k in sorted(ids):
            target = requests[k]['target']
            mate, = ids-{k}
            partner = requests[mate]['target']
            roles = dict(zip(ROLES,(target,partner,other),strict=True))
            ex = Example(**{f:requests[k][f] for f in Example.__annotations__})
            for role,h in roles.items():
                arm = arms[h]
                need((k in arm['offered'])==(role!='both_supervised'),'incomplete pair rotation')
                status = arm['stage'].lookup(ex,weights=arm['weights'])
                need(status['source_start']['status']=='absent_in_stage' and
                     status['target_in_layout']['status']==('absent_in_stage' if role=='target_held' else 'observed'),
                     'reused validation start or no matched supervision in layout')
            mapping[k] = dict(mate=mate,**requests[k],**{r:arms[h]['weights'] for r,h in roles.items()})
    need(len({(r['source'],r['start'],r['template'],r['layout'],r['target'],r['seed'])
              for r in mapping.values()})==len(mapping),'request was renamed or replaced')
    return mapping


def check_event(event):
    need(type(event) is dict and set(event)=={'choice','strict20',*FLAGS},'incomplete event')
    need(event['choice'] in CHOICES and all(type(event[f]) is bool for f in FLAGS),'missing outcome')
    need(type(event['strict20']) is bool if event['followed'] else event['strict20'] is None,
         'strict20 must be conditional on follow-up')
    need((not event['followed'] or event['lost'] or event['strict']) and
         not (event['strict'] and (event['lost'] or event['endpoint_contact'])) and
         event['carried_clear']<=event['transport']<=event['lift']<=event['grasp'] and
         event['regrasp']<=event['grasp'] and (event['choice']!='requested' or event['grasp']) and
         (event['choice']!='none' or not event['grasp']),'inconsistent physical events')
    return dict(event,requested=event['choice']=='requested')


def count(rows):
    first = Counter(r['choice'] for r in rows)
    return dict(n=len(rows),first={k:first[k] for k in CHOICES},
                **{k:sum(r[k] for r in rows) for k in FLAGS},
                strict20=sum(r['strict20'] is True for r in rows),
                strict_after_requested_first=sum(r['requested'] and r['strict'] for r in rows))


def changes(left,right):
    return {f:paired((a[f],b[f]) for a,b in zip(left,right,strict=True))
            for f in ('requested','strict','other_run3')}


def report(studies,results,*,reference=None):
    """Score exactly one verified entry per (snapshot, request); no selective abstention."""
    keys = roster(studies)
    models = {r[role] for r in keys.values() for role in ROLES}
    need(set(results)==models,'missing or unbound snapshots')
    if reference is not None:
        need(set(reference)==set(keys),'unmatched reference')
    for rows in results.values():
        need(set(rows)==set(keys),'missing, extra or unbound request')
    matrix = {k:{role:check_event(results[r[role]][k]) for role in ROLES} for k,r in keys.items()}
    if reference is not None:
        for k in keys:
            matrix[k]['reference'] = check_event(reference[k])
    roles = (('reference',) if reference is not None else ())+ROLES

    def summarize(ids):
        columns = {role:[matrix[k][role] for k in ids] for role in roles}
        # Each requested target's own held-out snapshot, then its mate in THAT snapshot.
        mates = [matrix[keys[k]['mate']]['partner_held'] for k in ids]
        return dict(levels={r:count(rows) for r,rows in columns.items()},
                    same_request={a+'_to_'+b:changes(columns[a],columns[b]) for a,b in combinations(roles,2)},
                    same_frame=dict(control=count(mates),control_to_held=changes(mates,columns['target_held']),
                                    both_pass={f:sum(a[f] and b[f] for a,b in zip(mates,columns['target_held'],strict=True))
                                               for f in ('requested','strict')}))

    by_target,by_layout,cross = defaultdict(list),defaultdict(list),defaultdict(lambda:defaultdict(list))
    for k,r in keys.items():
        by_target[r['target']].append(k)
        by_layout[r['layout']].append(k)
        cross[r['target']][r['layout']].append(k)
    return dict(schema='vla-diag-target-rotation-v1',assignment=digest(keys),
                commitments=sorted(pin for doc,pin in studies),source_starts=len({(r['source'],r['start'])
                for r in keys.values()}),packets=len(keys)//2,requests=len(keys),adapted_trials=3*len(keys),
                all=summarize(list(keys)),by_target={k:summarize(v) for k,v in by_target.items()},
                by_layout={k:summarize(v) for k,v in by_layout.items()},
                target_layout={k:{f:summarize(ids) for f,ids in group.items()} for k,group in cross.items()},
                stage_only=True,pretraining='unknown',causal_attribution='not_identified')
