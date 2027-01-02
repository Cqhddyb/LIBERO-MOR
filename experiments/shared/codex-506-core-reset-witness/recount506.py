"""Read the fixed 506 archive projection. This does not authenticate new rollouts."""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import anchors506 as a
from anchors506 import need, pin, decode

PROOF = '8a73a53c31afcaefe0609c1c27982689cf1697b352a8e005a0dbbb47324f61e5'


def count(items):
    bits = list(items)
    return dict(n=len(bits),exact=sum(bits) if bits else None)


def panel(keys, layout):
    slots = {}
    for k,b in keys.items():
        need(slots.setdefault(layout[k],b) is b, 'repeated layout changed')
    return dict(conditions=count(keys.values()),starts=count(slots.values()))


def build():
    _,_,plan,public,pairs,layout,classes = a.inputs()
    proof = decode((HERE/'matches.json').read_bytes())
    need(pin(proof) == PROOF and proof == a.seal(proof['rows'],plan), 'archive proof')
    a.verify(proof['rows'],plan,public,layout,classes)
    models = {}
    for m,bits in zip(plan[0],proof['rows'],strict=True):
        stream = iter(bits)
        row = models[m] = dict(own_gate=next(stream))
        for name,items in plan[2]:
            table = {k:next(stream) for k,v in items}
            row[name] = panel(table,layout)
            if name == 'tool':
                row['tool_by_task'] = {t:panel({k:b for k,b in table.items() if k.split('__')[0]==t},layout)
                                      for t in a.PACE_REPRESENTATIVE_TASKS}
                row['tool_by_probe'] = {p:count(b for k,b in table.items() if k.endswith('__'+p))
                                        for p in ('s0','C3a_displacement')}
        need(next(stream,None) is None, 'surplus bits')
    return dict(schema='same-key-handover-audit-v1',proof=PROOF, own_gates=count(r['own_gate'] for r in models.values()),
                tool_tracks=dict(conditions=39,starts=24,both_equal=True),models=models,
                public_intersections=pairs, new_policy_trials=0, native_pace_checked=False)


def text(doc):
    def fmt(k):
        return f"{k['exact']}/{k['n']}" if k['n'] else 'NA'
    rows = ['Same-key reset comparison only. Native Core vs both tool tracks, not native Pace.',
            'Policy                Gate    Tool conditions   Starts   Feasible s0   C1     CPU fixture']
    for m,r in doc['models'].items():
        rows.append(f"{m:<21} {str(r['own_gate']):<7} {fmt(r['tool']['conditions']):<17} "
                    f"{fmt(r['tool']['starts']):<8} {fmt(r['feasible_clean']['starts']):<13} "
                    f"{fmt(r['feasible_c1']['starts']):<6} {fmt(r['fixture']['starts'])}")
    return '\n'.join(rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json',action='store_true')
    parser.add_argument('--save',action='store_true',help='create a new report; never overwrites')
    args = parser.parse_args()
    doc = build()
    dest = HERE/'report.json'
    if args.save:
        with dest.open('xb') as f:
            f.write(json.dumps(doc,sort_keys=True,separators=(',',':'),allow_nan=False).encode()+b'\n')
    need(pin(decode(dest.read_bytes())) == pin(doc),'published report mismatch')
    print(json.dumps(doc,sort_keys=True) if args.json else text(doc))
