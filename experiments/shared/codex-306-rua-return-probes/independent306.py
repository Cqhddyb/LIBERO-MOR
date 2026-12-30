"""Direct recount by offsets, without importing the primary prompt builder or scorer.
Only checks the frozen layouts. Reproduction of actual camera bytes requires the original host.
"""
import gzip
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
CONTROLS = HERE.parent/'codex-293-rua-split-repair'
ARMS = ('location','intent','mismatch','retry')
PHASES = {'dev':('pilot.json.gz',4,'e85059830bc277602f773d459cfca5f0773b2a3d04431f9fdfa152dc3d2a420e'),
          'transfer':('rest.json.gz',146,'79497a11ee1718eb2f092a479a28563d814dded44ae77a40585a2182d98abdd5')}


def need(ok):
    if not ok:
        raise ValueError('inconsistent physical panel, answer, comparison or count')


def read(p):
    raw = p.read_bytes()
    return json.loads(gzip.decompress(raw) if p.suffix=='.gz' else raw)


def digest(o):
    return hashlib.sha256(json.dumps(o,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def location(row):
    streams = row['physical']['streams']
    if any(set(s[270:280])!={'0'} for s in streams['fingers'].values()):
        return None
    bins = [which for which,name in enumerate(('ap','ar')) if set(streams['atoms'][name][270:280]) <= {'1','3'}]
    return bins[0] if len(bins)==1 else None


def recount(phase, *, show=False):
    file,n,ctrl = PHASES[phase]
    controls = read(CONTROLS/file)
    need(digest(controls)==ctrl and len(controls)==8*n)
    paper = read(HERE/(phase+'-card.json'))
    proof = read(HERE/(phase+'.json.gz'))
    need(digest(proof)==paper['receipt'] and paper['plan']==proof['plan'] and paper['resets']==n)
    bits = []
    calls = proof['calls']
    need(len(calls)==paper['questions']==len({c['question'] for c in calls})==28*n)
    for r in calls:
        f,t = r['logits']
        a = 2 if f==t else int(t>f)
        need(r['answer']==('false','true','INVALID')[a])
        bits.append(a)
    fields = {k:{} for k in ARMS}
    groups = {'ready':[], 'wrong_bin':[], 'unknown':[]}
    for i in range(2*n):
        observed, = {location(row) for row in controls[4*i:4*i+4]}
        for wanted in (0,1):
            wrong = None if observed is None else int(observed!=wanted)
            success = []
            for j,(k,truth) in enumerate(zip(ARMS,(observed,wanted,wrong,wrong))):
                offset = 14*i+(0 if not j else 6*wanted+2*j)
                pair = tuple(bits[offset:offset+2])
                ok = truth is not None and pair==(truth,1-truth)
                fields[k][i,-1 if not j else wanted] = (truth,pair,ok)
                success.append(ok)
            groups['unknown' if wrong is None else ('ready','wrong_bin')[wrong]].append(success)
    for k,matrix in fields.items():
        a = paper['fields'][k]
        rows = list(matrix.values())
        need(a['total']==len(rows) and a['scorable']==sum(t is not None for t,_,_ in rows))
        need(a['both_correct']==sum(x[2] for x in rows) and a['literal_same']==sum(x==y!=2 for _,(x,y),_ in rows))
        need(a['one_or_more_invalid']==sum(2 in b for _,b,_ in rows))
        for j,label in enumerate(('direct','reverse')):
            need(a[label]==dict(literal_true=sum(b[j]==1 for _,b,_ in rows),valid=sum(b[j]<2 for _,b,_ in rows),
                 correct=sum(b[j]==(t^j) for t,b,_ in rows if t is not None)))
        for axis in ('change_frame','change_goal'):
            if axis not in a:
                continue
            pairs = [(cell,matrix[(i^1,w) if axis=='change_frame' else (i,w^1)]) for (i,w),cell in matrix.items()
                     if (i%2==0 if axis=='change_frame' else w==0)]
            eligible = [(x,y) for x,y in pairs if {x[0],y[0]}=={0,1}]
            need(a[axis]==dict(total=len(pairs),opposite_truth=len(eligible),
                               both_correct_under_both_codes=sum(x[2] and y[2] for x,y in eligible)))
    for k,data in groups.items():
        need(paper['intersections'][k]==dict(n=len(data),both_inputs=sum(all(v[:2]) for v in data),
             inputs_and_comparison=sum(all(v[:3]) for v in data),all_four=sum(all(v) for v in data),
             comparison_not_retry=sum(v[2] and not v[3] for v in data),retry_not_comparison=sum(v[3] and not v[2] for v in data)))
    need(paper['worker_ns']==sum(c['local_ns'] for c in calls) and
         paper['host_wait_ns']==sum(h['wait_ns'] for h in proof['host']))
    if show:
        # Descriptive follow-up: the marginal number of retries conflates recovery and damage.
        for truth,name in ((1,'wrong_bin'),(0,'ready'),(None,'unresolved')):
            pairs = [bits for t,bits,_ in fields['retry'].values() if truth==t]
            counts = []
            for j in (0,1):
                counts.append(dict(retry=sum(b[j]==1-j for b in pairs),hold=sum(b[j]==j for b in pairs),
                                   tie=sum(b[j]==2 for b in pairs)))
            print(phase,name,len(pairs),'direct / reverse',*counts)
    return digest(paper)


if __name__=='__main__':
    for phase in sys.argv[1:] or PHASES:
        print(phase,recount(phase,show=True))
