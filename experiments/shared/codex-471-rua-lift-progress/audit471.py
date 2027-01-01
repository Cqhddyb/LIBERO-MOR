"""Regrade only the public 439, 441 and 443 lift receipts. No new episodes or routing."""
import argparse
from collections import Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
VIS = SHARED/'codex-443-rua-visual-release'
sys.path[:0] = [str(HERE.parents[2]/'scripts'),str(VIS)]
import vla_diag_rua_lift_progress as progress
from vla_diag_rua import lift, load_window, canonical, digest, need, read, save
import release443 as visual

PIN = 'db557c230ead8eb919d6caaf55e40050d0cf7269f55cec782fe273bce9c3c262'
REPORT = '8ce85fbd1d4380865738df8550168cf3e486873f3401ab17da360abdc8b2b28b'
EVIDENCE = {'pilot':'acf60a38837e05c2e3be6581515101b80c9d2a63d445244406e50d1e1ab4fe51',
            'rest':'6e9bc34b9b96480440bd15d11fe535e72101016f9df72141736a329242a2fa4f'}


def paired(a, b):
    def inventory(rows):
        d = {(x['quartet'],x['role']):x for x in rows}
        need(len(rows)==len(d)>0, 'duplicate request')
        return d
    left, right = inventory(a), inventory(b)
    need(left.keys()==right.keys(), 'not paired')
    changes = Counter()
    for k,x in left.items():
        y = right[k]
        changes[x['first_missing']+' -> '+y['first_missing']] += 1
    return dict(requests=len(a), transitions=dict(changes),
                both_nominal_different_strict=sum(x['nominal'] and right[k]['nominal'] and
                 x['reached']['strict']!=right[k]['reached']['strict'] for k,x in left.items()))


def regrade():
    data = visual.design()
    cat, spec, _ = data
    need(digest(spec)==PIN, 'wrong visual release')
    combined = visual.summarize(visual.INDEX, [row for phase in visual.ORDER for row in visual.check(data, phase)['rows']])
    need(digest(combined)==REPORT==digest(read(VIS/'report.json')), 'visual report changed')
    groups = {}
    used = set()

    def include(group, plan, doc, expected):
        result = lift.verify(cat,plan,digest(plan),doc,expected)
        card = progress.from_verified(result,doc)
        keys = {job['key'] for job in plan['jobs']}
        need(len(keys)==len(card['rows'])==4 and not used.intersection(keys), 'overlapping evidence')
        used.update(keys)
        groups.setdefault(group,[]).append(card)

    for number,(name,registration,summary) in load_window.EXAMPLES.items():
        base = SHARED/name
        plan, report = read(base/'release.json'), read(base/'report.json')
        need(digest(plan)==registration==report['release'] and digest(report)==summary, 'changed controls')
        for mode,p in plan['plans'].items():
            ev = lift.ref.ref.read(base/(mode+'.json.gz'))
            seal = report['seals'][mode] if number=='439' else report['routes'][mode]['seal']
            include(number+'-'+mode,p,ev,seal)
    for phase in visual.ORDER:
        doc = lift.ref.ref.read(VIS/(phase+'.json.gz'))
        need(digest(doc)==EVIDENCE[phase], 'changed visual evidence')
        for label,i,end in visual.batches(phase):
            for mode in visual.MODES:
                p = spec['batches'][label]['plans'][mode]
                ev = doc[label][mode]
                include(f'443-{end}-{mode}',p,ev,digest(ev))
    need(len(used)==84 and len(groups)==9, 'wrong panel')
    rows = {k:[r for card in cards for r in card['rows']] for k,cards in groups.items()}
    out = {}
    for key,items in rows.items():
        need(len(items)==(16 if key.startswith('443-') else 4), 'group coverage')
        out[key] = dict(cards=[digest(c) for c in groups[key]],summary=progress.summarize(items))
    pairs = {str(end):paired(rows[f'443-{end}-live'], rows[f'443-{end}-inverse']) for end in (150,210)}
    return dict(version=progress.VERSION, groups=out, live_to_inverse=pairs,
                distinct_traces=len(used), new_model_calls=0, new_rollouts=0, participant_score=None)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--save',action='store_true')
    args = parser.parse_args()
    report = regrade()
    if args.save:
        save(HERE/'summary.json',report)
    need(canonical(report)==canonical(read(HERE/'summary.json')),'changed result')
    for name,result in report['groups'].items():
        s = result['summary']
        print(name,s['requests'],s['nominal']['count'], {k:v for k,v in s['first_missing'].items() if v},
              'nominal:',{k:v for k,v in s['nominal']['first_missing'].items() if v})
    print(report['live_to_inverse'], digest(report))
