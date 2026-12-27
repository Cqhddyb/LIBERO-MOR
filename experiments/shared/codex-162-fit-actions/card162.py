"""Local-only join: offline proposal diagnostics and earlier closed-loop controls."""
import gzip
from hashlib import sha256
import json

import design162 as d
from design162 import c, p, score, require, digest
from factor_eval_spec import dev_keys

BASELINE = 'e3e24b98fb38a8c8416d8e1b7b0acb1f6248757fa0f549f5547a47b55e7baa6a'
ADAPTED = '6448fd05235a514935edd32dc33abce60cd320122edb751659db5521cd14e979'


def history():
    # These public files contain other rows. Filter by exact training key before reading any outcome.
    ref = (d.HERE.parent/'codex-030-benchmark-execution'/'factor_projection.json').read_bytes().replace(b'\r\n',b'\n')
    require(sha256(ref).hexdigest()==BASELINE, 'baseline archive changed')
    base = json.loads(ref)['rows'][0]
    require(base['key']==['A0',0,0] and base['weights']==d.weights()[-1],'not original A0')
    roster = {tuple(r['sample']['key']):i for i,r in enumerate(c.inputs())}
    observed = {}
    for key,values in zip(dev_keys('A0'),base['dev'],strict=True):
        if key in roster:
            observed[-1,roster[key]] = (values[0]==key[3],values[1])
    data = json.loads(gzip.decompress((p.HERE/'validation.json.gz').read_bytes()))
    require(digest(data)==ADAPTED,'adapted archive changed')
    for doc in data:
        h = doc['plan']['held']
        require(doc['plan']['adapter']['interface']['revision']==d.weights()[h], 'different snapshot')
        for r in doc['rows']:
            key = tuple(r['key'])
            if key not in roster:
                continue
            i = roster[key]
            require(i in d.ids(h) and (h,i) not in observed and r['cpu'] is True, 'invalid historical match')
            observed[h,i] = (r['first']==key[3], r['score']['strict'])
    require(set(observed)=={(h,i) for h in d.MODELS for i in d.ids(h)},'missing historical control')
    return observed


def edge_ok(s,j):
    row=s['edges'][j]
    return row['before']==row['after']==4


def summarize(rows,prior):
    matches=[[edge_ok(r,j) for j in range(2)] for r in rows]
    return dict(all=score.summarize(rows,c.PHASES),
                phases={k:score.summarize(rows,[k]) for k in c.PHASES},
                close8=sum(x for x,y in matches),open8=sum(y for x,y in matches),
                both=sum(x and y for x,y in matches),
                old_closed_loop=dict(n=len(prior),first=sum(x for x,y in prior),strict=sum(y for x,y in prior)))


def compare(records,h,prior):
    ids = d.ids(h)
    def group(a):
        return summarize([records[a,i] for i in ids],[prior[a,i] for i in ids])
    def paired(phases):
        a,b = [[score.summarize([records[k,i]],phases) for i in ids] for k in (-1,h)]
        out = {}
        for metric in ['xyz_mae','rot_mae','sign_ok']:
            delta = [(y[metric]-x[metric])*(1 if metric=='sign_ok' else -1) for x,y in zip(a,b,strict=True)]
            out[metric] = dict(better=sum(v>0 for v in delta),tied=delta.count(0),worse=sum(v<0 for v in delta))
        return out
    return dict(held=p.DEV[h],ids=ids,base=group(-1),adapted=group(h),paired=paired(c.PHASES),
                paired_phases={k:paired([k]) for k in c.PHASES})


def build(pilots,rest):
    records = d.join(pilots,rest)
    prior = history()
    return dict(version=d.VERSION, receipts=[digest(pilots),digest(rest)], old=[BASELINE,ADAPTED],
                unique_demos=len(c.inputs()),weights=len(d.MODELS),weight_demo_pairs=len(records),
                fresh_calls=len(records)*len(d.STARTS), commands=len(records)*len(d.PHASES),
                unmodified=summarize([records[-1,i] for i in d.ids(-1)],[prior[-1,i] for i in d.ids(-1)]),
                arms=[compare(records,h,prior) for h in range(3)],new_physical_trials=0,ood_eligible=False)


def show(report):
    for key in ('fresh_calls','commands','receipts'):
        print(key,report[key])
    for arm in report['arms']:
        print(arm['held'],arm['paired'])
        for key in ('base','adapted'):
            s=arm[key]; z=s['all']
            print(key,'xyz/rot',round(z['xyz_mae'],6),round(z['rot_mae'],6),
                  'sign',z['sign_ok'],z['ticks'],'edges',s['close8'],s['open8'],s['both'],'old',s['old_closed_loop'])


PINS = ['5b663f75fe23586d8e7eac063185d509f0b9170a59dcd40420ad67e684b43ccf',
        '474b4ee6dd37cac7296f41fbdd86f016bfcdbec816638d8db51255ace7835348']


def boundaries(records):
    def split(h,ids):
        rows=[records[h,i] for i in ids]
        return [[sum(r['edges'][j][k] for r in rows) for k in ('before','after')] for j in range(2)]
    return {p.DEV[h]:dict(base=split(-1,d.ids(h)),adapted=split(h,d.ids(h))) for h in range(3)}


def archived():
    pilot = p.read(d.HERE/'pilot.json')
    raw = gzip.decompress((d.HERE/'rest.json.gz').read_bytes())
    remaining = json.loads(raw)
    require(raw==d.encode(remaining)+b'\n' and [digest(pilot),digest(remaining)]==PINS, 'receipt drift')
    result = build(pilot,remaining)
    require(d.encode(result)==d.encode(p.read(d.HERE/'card.json')),'summary changed')
    return result,boundaries(d.join(pilot,remaining))


if __name__ == '__main__':
    report, edges = archived()
    show(report)
    print('Matched signs for four ticks [before, after] each of close and open:',edges)
