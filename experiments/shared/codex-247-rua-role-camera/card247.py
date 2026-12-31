"""Offline, standard-library reader. Never starts a renderer, policy or robot."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
from statistics import median

HERE = Path(__file__).resolve().parent
REF = HERE.parent/'codex-147-rua-camera-budget'
MODES = ('separate','fanout')
GUARD = 120_000_000_000
BLACK = hashlib.sha256(bytes(256*256*3)).hexdigest()
ARCHIVES = {'pilot.json':'87ab3011ec7c849d7d0214bcc2f27a55940d96ac971a5d9ddf52a9327daa4554',
            'pairs.json.gz':'443642db003081a374b0cfc35525dcc86690de07401b95db9ed7870b68625a2c'}


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(',',':'), allow_nan=False).encode()


def pin(obj):
    return hashlib.sha256(encode(obj)).hexdigest()


def archive_bytes(path):
    # Git may check out canonical one-line JSON as CRLF. Never normalize compressed bytes.
    data = path.read_bytes()
    return data[:-2]+b'\n' if path.suffix=='.json' and data.endswith(b'\r\n') else data


def read(path):
    data = archive_bytes(path)
    if path.suffix=='.gz':
        data = gzip.decompress(data)
    value = json.loads(data)
    need(data==encode(value)+b'\n','noncanonical or repeated fields')
    return value


def roster():
    for file, digest in ARCHIVES.items():
        need(hashlib.sha256(archive_bytes(REF/file)).hexdigest()==digest,'changed reference archive')
    ref = [read(REF/'pilot.json'),*read(REF/'pairs.json.gz')]
    need(len(ref)==20,'wrong route count')
    entries = []
    for g,doc in enumerate(ref):
        label = doc['label']
        a,b = doc['arms']
        i = 4*g+(g//4+g%4)%4
        need(label['group']==g and label['branch']==i and a['end']==b['end']=='complete' and
             a['views']==b['views'] and len(a['views'])==58 and a['views'][28]==BLACK and
             a['prefix']==b['prefix']==doc['replay']['full'] and a['returns']==b['returns'] and
             a['returns']*10+a['direct_ticks']==280,'bad original motion')
        basis = dict(version='rua-dual-role-publications-v1',group=g,source=label['source'],branch=i,
                     guard_ns=GUARD,hz=20,ticks=280,every=10,repeats=2,black_front_at=140,
                     visible={'planner':['full','left'],'skill':['right','full']},
                     order=list(MODES[::-1] if g%2 else MODES),first='skill' if g%2 else 'planner')
        entries.append(dict(**basis,reference=pin(doc),tickets={m:pin([basis,m]) for m in MODES}))
    need(len({t for row in entries for t in row['tickets'].values()})==40,'duplicate ticket')
    return entries, ref


def check(entry, doc, pair):
    need(set(pair)=={'group','arms','replay'} and type(pair['group']) is int and pair['group']==entry['group']
         and type(pair['arms']) is list and len(pair['arms'])==2,'incomplete pair')
    need(entry['reference']==pin(doc) and pair['replay']==doc['replay']['full'],'changed replay')
    ref = doc['arms'][0]
    for m,a in zip(entry['order'],pair['arms'],strict=True):
        cap = 116 if m=='separate' else 58
        expected = dict(mode=m,ticket=entry['tickets'][m],requests=232,captures=cap,hits=232-cap,
                        published=116,ticks=280,returns=ref['returns'],grants=ref['grants'],
                        direct_ticks=ref['direct_ticks'],prefix=pair['replay'])
        need(set(a)==set(expected)|{'views','wall_ns','wait_ns','deliveries'} and
             encode({k:a[k] for k in expected})==encode(expected),'wrong trial, accounting or motion')
        need(type(a['wall_ns']) is type(a['wait_ns']) is int and 0<a['wait_ns']<=a['wall_ns']<GUARD,
             'timer or accounting error')
        rows = a['views']
        need(type(rows) is list and len(rows)==29,'missing observation period')
        sequence = []
        for j,row in enumerate(rows):
            need(type(row) is list and len(row)==4 and all(type(x) is str and re.fullmatch('[0-9a-f]{64}',x)
                                                          for x in row),'bad image digest')
            front,wrist,right,left = row
            need([front,wrist]==ref['views'][2*j:2*j+2] and wrist!=left and BLACK not in (wrist,left)
                 and (front==right==BLACK if j==14 else front!=right and BLACK not in (front,right)),
                 'role image is absent, identical or on the wrong tick')
            # Reconstruct actual delivery order, not just the set of distinct frames.
            first = (entry['group']+j)%2
            for reader in (first,1-first,1-first,first):
                role = 'skill' if reader else 'planner'
                f,w = (right,wrist) if reader else (front,left)
                sequence.extend([[10*j,role,'agentview',f],[10*j,role,'robot0_eye_in_hand',w]])
        need(pin(sequence)==a['deliveries'],'changed read order or content')
    need(pair['arms'][0]['views']==pair['arms'][1]['views'],'different visible evidence')


def audit(split, ledger):
    entries,old = roster()
    need(split in ('pilot','transfer'),'unknown split')
    ids = range(4) if split=='pilot' else range(4,20)
    need(set(ledger)=={'plan','split','pairs'} and ledger['plan']==pin(entries) and ledger['split']==split
         and type(ledger['pairs']) is list and len(ledger['pairs'])==len(ids),'unregistered or incomplete panel')
    pairs = []
    for g,pair in zip(ids,ledger['pairs'],strict=True):
        check(entries[g],old[g],pair)
        pairs.append({a['mode']:a for a in pair['arms']})

    def contrast(group):
        out = {'pairs':len(group)}
        for field in ('wall_ns','wait_ns'):
            x = [(p['separate'][field],p['fanout'][field]) for p in group]
            out[field] = dict(fanout_lower=sum(a>b for a,b in x),tied=sum(a==b for a,b in x),
                              fanout_higher=sum(a<b for a,b in x),median_change_ns=median(b-a for a,b in x),
                              median_reduction_pct=median(100*(a-b)/a for a,b in x))
        return out

    fields = 'requests captures published hits ticks grants returns direct_ticks wall_ns wait_ns'.split()
    totals = {m:{k:sum(p[m][k] for p in pairs) for k in fields} for m in MODES}
    return dict(split=split,plan=pin(entries),ledger=pin(ledger),totals=totals,overall=contrast(pairs),
                first={m:contrast([p for p in pairs if next(iter(p))==m]) for m in MODES},
                policy_queries=0,task_score=None)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('split',choices=('plan','pilot','transfer'))
    ap.add_argument('--ledger',type=Path)
    args = ap.parse_args()
    plan = roster()[0]
    need(read(HERE/'plan.json')==plan,'published plan differs')
    if args.split=='plan':
        print(pin(plan))
    else:
        f = HERE/('pilot.json' if args.split=='pilot' else 'transfer.json.gz')
        result = audit(args.split,read(args.ledger or f))
        if not args.ledger:
            need(encode(result)==encode(read(HERE/(args.split+'-card.json'))),'published card differs')
        print(json.dumps(result,indent=2,sort_keys=True))
