"""Rebuild paired bit counts using only the Python standard library and the old independent reader."""
from collections import Counter
import gzip
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/'codex-252-rua-learned-command-fidelity'
sys.path.insert(0,str(OLD))
import independent252 as original
from independent252 import canonical,check,fingerprint,parse

PLAN = '10e4f5c03579691ef5188ec435697ae5e398148442784066af7571ada8647ad5'
PILOT = '8c8a15b3aa671ef32227e2ecf498e2a7b3d7de6e42ffe15ab37b00f0c83f7a89'
REST = '2bab5c2cdb15cb18ef792d99a0b381d97301cfd04d4b67ef81ea45e1aa254e5a'
ARMS = ('original','xyz','rot','both')


def binary(vectors):
    if not vectors:
        return None
    n = len(vectors)
    table = {format(i,'04b'):0 for i in range(16)}
    for v in vectors:
        check(len(v)==4 and all(type(x) is bool for x in v),'unobserved bit')
        table[''.join('1' if x else '0' for x in v)] += 1
    patterns = {'unchanged':'0000','joint_only':'0001','xyz_only':'0101','rot_only':'0011',
                'either_alone':'0111','cancel_xyz':'0100','cancel_rot':'0010','cancel_both':'0110'}
    counts = {key:table[s]+table[format(15-int(s,2),'04b')] for key,s in patterns.items()}
    check(sum(counts.values())==n,'not exhaustive')
    cols = list(zip(*vectors,strict=True))
    ones = dict(zip(ARMS,map(sum,cols),strict=True))
    changes = {}
    for i in range(1,4):
        changes[ARMS[i]] = dict(loss=sum(m for s,m in table.items() if s[0]+s[i]=='10'),
                                gain=sum(m for s,m in table.items() if s[0]+s[i]=='01'))
    contrast = ones['both']+ones['original']-ones['xyz']-ones['rot']
    hist = Counter(str(s[::3].count('1')-s[1:3].count('1')) for s in
                   [''.join(str(int(x)) for x in row) for row in vectors])
    return dict(n=n,ones=ones,changes=changes,patterns=counts,bits=table,
                interaction_counts={str(k):hist[str(k)] for k in range(-2,3)},interaction_sum=contrast,
                interaction_per_request=contrast/n)


def describe(quartets):
    check(len(quartets)==63,'wrong group count')
    info = {}
    events = [[original.rebuild(v) for v in row] for row in quartets]
    for j,k in enumerate(ARMS):
        flags = [q[j] for q in events]
        counts = Counter(state for _,state in flags)
        info[k] = dict(ever_strict=63-counts['never'],lost=sum(s!='never' and not x['strict'] for x,s in flags),
                       lost_after_hold=sum(s=='passed' and not x['strict'] for x,s in flags),
                       strict20={n:counts[n] for n in ('never','late','failed','passed')})
        if j in (1,2):
            for name,area,key in [('first_numeric','wire','first'),('first_wire','wire','first_wire'),
                                  ('first_state','change','first_state')]:
                info[k][name] = dict(Counter(str(q[j][area][key]) for q in quartets))
            info[k]['different_end'] = sum(q[0]['physical']['end']!=q[j]['physical']['end'] for q in quartets)
    metrics = {k:binary([[f[k] for f,s in q] for q in events]) for k in ('strict','tolerant','ever_strict','other_run3')}
    observed = [[s=='passed' for _,s in q] for q in events if all(s in ('passed','failed') for _,s in q)]
    return dict(conditions=info,metrics=metrics,common_holds=binary(observed))


def compressed(folder,name):
    path = folder/(name+'.json.gz')
    check(path.is_file() and not path.is_symlink(),'missing or indirect source')
    return parse(gzip.decompress(path.read_bytes()))


def rebuild():
    parent = fingerprint(original.complete(OLD))
    plan = compressed(HERE,'plan')
    check(fingerprint(plan)==PLAN and plan['control_card']==parent and plan['history']==original.PLAN,'plan drift')
    check({p.name for p in HERE.glob('*.json.gz')}=={'plan.json.gz','pilot.json.gz','rest.json.gz'},'partial panel')
    first,rest = [compressed(HERE,n) for n in ('pilot','rest')]
    check(len(first)==8 and len(rest)==496 and fingerprint(first)==PILOT and fingerprint(rest)==REST,'unsealed batch')
    names = ['control','pilot']+['shard%d'%k for k in range(6)]
    history = {(v['ticket']['slot'],v['ticket']['mode']):v for n in names for v in compressed(OLD,n)}
    check(len(history)==378,'old panel drift')
    slots = sorted(i for i,m in history if m=='f32')
    new = {}
    for i,(j,row) in enumerate(zip(plan['jobs'],first+rest,strict=True)):
        slot = slots[i//4]
        mode = ('q127','q7')[(i//2)%2]
        axis = ARMS[1+i%2]
        check(j['index']==i and j['slot']==slot and j['mode']==mode and j['axis']==axis,'misalignment')
        ref = history[slot,'f32']
        check(fingerprint(row['ticket'])==fingerprint(dict(index=i,plan=PLAN,key=j['key'])) and
              row['replay']==fingerprint(row['physical']) and row['physical']['commands_sha256']==j['commands'] and
              row['prefix']==ref['prefix'] and ref['ticket']['parent']==j['parent'],'motion mismatch')
        new[slot,mode,axis] = row
    check(len(new)==504,'incomplete factorial')
    out = {}
    for side,source in enumerate(('tbd','molmo')):
        out[source] = {m:describe([(history[i,'f32'],new[i,m,'xyz'],new[i,m,'rot'],history[i,m])
                                   for i in slots if i%2==side]) for m in ('q127','q7')}
    return dict(schema='rua-motion-groups-v1',arms=list(ARMS),plan=PLAN,receipts=fingerprint(first+rest),
                parent=parent,paired_starts=63,original_starts=68,excluded_pairs=5,original_score=None,
                reused=378,new_controls=504,new_policy_trials=0,per_source=out)


if __name__=='__main__':
    report = rebuild()
    if sys.argv[1:]==['--json']:
        print(canonical(report).decode())
    else:
        check(len(sys.argv)==1 and fingerprint(parse((HERE/'card.json').read_bytes()))==fingerprint(report),'card drift')
        print('verified',fingerprint(report))
