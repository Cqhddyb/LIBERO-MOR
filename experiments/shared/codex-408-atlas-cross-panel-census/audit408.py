"""Independent relational recount of the public projection. No generator or scorer imports."""
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

HERE = Path(__file__).resolve().parent
CARD = '588f63be1c3e37fcfe0efa414671316b82ddccb725c405bb69dab5521615d7ab'


def dump(data):
    return json.dumps(data,sort_keys=True,separators=(',',':'),allow_nan=False)


def verify():
    card = json.loads((HERE/'card.json').read_bytes())
    raw = gzip.decompress((HERE/'panels.json.gz').read_bytes())
    doc = json.loads(raw)
    if (sha256(dump(card).encode()).hexdigest()!=CARD or raw!=(dump(doc)+'\n').encode() or
            sha256(raw[:-1]).hexdigest()!=card['ledger'] or doc['sources']!=card['sources']):
        raise ValueError('different frozen snapshot')
    db = sqlite3.connect(':memory:')
    keys = 'surfaces inventories graphs layout_specs starts meanings unordered_relations surface_goals graph_goals requests'.split()
    db.execute('create table evidence(source, matched, family, '+','.join(keys)+',unique(requests),unique(starts,meanings))')
    for r in doc['rows']:
        rel = r['relations']
        n = len(rel)
        if rel[0][0]=='align_depth':
            kind = 'ordered_slide' if n==2 else 'single_slide'
        else:
            kind = 'single_place' if n==1 else ('shared_receiver' if rel[0][2]==rel[1][2] else 'split_place')
        goal = rel if kind=='ordered_slide' else sorted(rel)
        room = r['surface']
        scene = [room,sorted(r['items'])]
        db.execute('insert into evidence values(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                   (r['source'],int('molmo' in r['models'] and 'tbd' in r['models']),kind,
                    room,dump(scene[1]),dump(scene),r['physical'],r['start'],dump(goal),dump(sorted(rel)),
                    dump([room,goal]),dump([scene,goal]),r['request']))
    def check(part,condition='1',args=()):
        expr = ','.join('count(distinct '+k+')' for k in keys)
        counts = db.execute('select '+expr+' from evidence where '+condition,args).fetchone()
        if dict(zip(keys,counts,strict=True))!=part:
            raise ValueError('mismatch: '+condition)
    check(card['union'])
    check(card['molmo_tbd_matched'],'matched')
    check(card['closed_native_panels'],"source='262'")
    check(card['placement_union'],"source!='402'")
    check(card['bidirectional_witness_panels'],"source!='262'")
    for label,col in [('source','source'),('surface','surfaces'),('family','family')]:
        for name,part in card['by_'+label].items():
            check(part,col+'=?',(name,))
    for key,part in card['overlap'].items():
        for unit in keys:
            count = db.execute('select count(*) from (select '+unit+' from evidence where source=? intersect '
                               'select '+unit+' from evidence where source=?)',key.split('_')).fetchone()[0]
            if count!=part[unit]:
                raise ValueError('bad overlap')
    hist = Counter(str(n) for n, in db.execute('select count(distinct surfaces) from evidence group by meanings'))
    db.close()
    if dict(hist)!=card['support_by_surfaces']:
        raise ValueError('incorrect support')
    return CARD


if __name__=='__main__':
    print(verify())
