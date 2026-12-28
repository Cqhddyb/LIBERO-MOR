"""Parse generated BDDL, and count units independently of the compiler's statistics."""
from __future__ import annotations

import argparse
from collections import Counter,defaultdict
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-031-atlas'))
from bank_audit import ROOMS,encode,need,parse,sha
import vla_diag_atlas_catalog as catalog


def inspect(record,text,source):
    m = record['task']
    evidence = record['evidence']
    need(evidence=={k:source[k] for k in ('witness','index','replay','trace','end')} and
         m['seed']==source['seed'] and m['scene_id']==source['scene'] and m['start_id']==source['start']
         and m['init']==source['init'] and m['request_id']==source['request']==source['start']+'--'+source['goal']
         and m['goal']==source['goal'] and sha(text.encode())==source['bddl']==m['bddl_sha256'], 'wrong source')
    parsed = parse(text)
    room = m['arena']
    if room in ROOMS:
        problem,table,fixture,_ = ROOMS[room]
    else:
        need(room in ('floor','coffee_table'),'unknown surface')
        problem,table,fixture = f'libero_{room}_manipulation',room,room
    names = parsed[':objects'][2::3]
    ids = [k+'_1' for k in names]
    need(names==record['objects'] and sorted(names)==sorted(m['slots_mm']) and
         parsed[':objects']==[v for k in names for v in (k+'_1','-',k)] and
         parsed['problem']==[problem] and parsed[':fixtures']==[table,'-',fixture] and
         parsed[':init']==[['On',item,table+'_slot_'+name] for item,name in zip(ids,names,strict=True)] and
         parsed[':language']==m['instruction'].split(),'wrong graph or text')
    prefix = text.partition('  (:language')[0].encode()
    need(sha(prefix)==m['physical_sha256'],'physical prefix changed')
    tags = [v[1][1] for v in parsed[':regions'] if v[0]=='contain_region']
    need(tags==[k for k in ids[2:4] if k != 'plate_1'],'wrong containment region')
    need(parsed[':goal']==[['And',*m['predicates']]] and len(m['predicates'])==2,'bad conjunction')
    targets = {'ap-br':(2,3),'ar-bp':(3,2),'ar-br':(3,3)}[source['goal']]
    interests = []
    for i,dest in enumerate(targets):
        relation,obj,region = parsed[':goal'][0][i+1]
        plate = ids[dest]=='plate_1'
        need(obj==ids[i] and relation==('on' if plate else 'in') and
             region==ids[dest]+('' if plate else '_contain_region'),'wrong target or destination')
        interests.extend([obj,ids[dest]])
    need(parsed[':obj_of_interest']==(ids[:2]+[ids[3]] if targets==(3,3) else interests),'object scope')
    goal = tuple(sorted(tuple(v) for v in parsed[':goal'][0][1:]))
    need(sha(encode(goal))==source['semantic']==m['semantic_id'],'semantic key drift')
    return room,tuple(names),goal,(m['seed'],sha(prefix),source['trace'],source['end'])


def recount(card,cases):
    data = gzip.decompress((HERE/'sources.json.gz').read_bytes())
    need(sha(data)==card['sources']==catalog.PIN,'source roster mismatch')
    selected = []
    for layer in ('original','low','shared','sorting'):
        rows = json.loads(data)['panels'][layer]
        selected.extend((layer,s) for s in rows if card['part']=='full' or s['start']==rows[0]['start'])
    groups = defaultdict(list)
    for (layer,source),(record,text) in zip(selected,cases,strict=True):
        need(layer==record['layer'],'crossed source layer')
        item = inspect(record,text,source)
        for group in (('all',None),('by_layer',layer),('by_workspace',item[0])):
            groups[group].append(item)
    for (field,name),rows in groups.items():
        actual = dict(requests=len(rows),workspaces=len({r for r,_,_,_ in rows}),
                      graphs=len({(r,o) for r,o,_,_ in rows}),starts=len({s for _,_,_,s in rows}),
                      object_pairs=len({o[:2] for _,o,_,_ in rows}),
                      graph_assignments=len({(r,o,g) for r,o,g,_ in rows}),semantics=len({g for _,_,g,_ in rows}))
        need(actual==(card['total'] if name is None else card[field][name]), 'different task counts')
    for ix,unit in [(2,'semantic'),(3,'start')]:
        hist = Counter(item[ix] for item in groups['all',None])
        counts = {str(k):v for k,v in Counter(hist.values()).items()}
        need(counts==card['requests_per_'+unit],'different multiplicity')
    for key,n in card['common_semantics'].items():
        a,b = key.split('+')
        need(n==len({x[2] for x in groups['by_layer',a]} & {x[2] for x in groups['by_layer',b]}),'overlap')
    return sha(encode(card))


def verify(part,out=None,create=False):
    card,cases = catalog.build(part)
    signature = recount(card,cases)
    if create:
        with (HERE/(part+'.json')).open('xb') as f:
            f.write(encode(card)+b'\n')
    need(catalog.catalog(part)[0]==card,'published result changed')
    if out:
        need(catalog.verify(out,part)==card,'changed export')
        docs = [(json.loads((out/f'{i:04d}/request.json').read_bytes()),
                 (out/f'{i:04d}/episode.bddl').read_bytes().decode()) for i in range(len(cases))]
        need(recount(card,docs)==signature,'export differs')
    return signature


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('part',choices=['pilot','full'])
    option = parser.add_mutually_exclusive_group()
    option.add_argument('--write',action='store_true')
    option.add_argument('--read-export',type=Path)
    args = parser.parse_args()
    print(verify(args.part,args.read_export,args.write))
