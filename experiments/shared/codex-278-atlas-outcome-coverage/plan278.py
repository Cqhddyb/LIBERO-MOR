"""Lock the exact two-model intersection on designs, before reducing native outcomes."""
import argparse
from collections import Counter
import gzip
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT/'codex-262-atlas-placement-inventory'), str(HERE.parents[2]/'scripts')]
import inventory262 as census
from inventory262 import CAT, MODELS, encode, load, pin, require, units

LEDGER = '12ef33c54538b8b08001cedb36c3faef543802de58ceae0133676e50296064c8'


def design(export=None):
    inventory = load((census.HERE/'card.json').read_bytes())
    if export is not None:
        rows = load(export.read_bytes())
    else:
        doc,rows = census.build()
        require(encode(doc)==encode(inventory),'changed source census')
    require(pin(rows)==inventory['ledger']==LEDGER,'changed census ledger')
    kept = [r for r in rows if set(MODELS)<=r['complete'].keys()]
    require(units(kept)==inventory['completed']['same_request']['molmo+tbd'],'changed intersection')
    mapping = {r['request_id']:r for r in kept}
    profiles = census.extra.roster()['profiles']
    peers = {k:dict(identity=p['identity'],block=p['horizon']) for k,p in profiles.items()}
    require(set(peers)==set(MODELS) and all(pin(p['identity'])==inventory['model_identities'][k]
            for k,p in peers.items()),'changed identity')
    catalog = {x['task']['request_id']:x for x,_ in CAT.catalog()[1]}
    high = {r['scene_id']:r['init'] for r in (v['task'] for v in catalog.values()) if r['scene_id'] in CAT.base.SCENES}
    roster = []
    for rid,r in mapping.items():
        require(not r['camera_excluded'] and r['complete']['molmo']==r['complete']['tbd'],'unmatched source')
        source = r['complete']['molmo']
        if len(r['predicates'])==1:
            require(source in ('172/174','177/182','190/191') and rid not in catalog,'bad single control')
            name = r['scene_id']
            scene,i = (CAT.low.SCENES[name],0) if source=='190/191' else (CAT.base.SCENES[name],high[name])
            meta = scene.compile(i,r['goal'])[0]
        else:
            require(source in ('244','245'),'bad joint assignment')
            meta = catalog[rid]['task']
        fields = ('request_id','scene_id','arena','start_id','seed','physical_sha256','bddl_sha256','semantic_id')
        require(all(r[k]==meta[k] for k in fields) and r['predicates']==sorted(meta['predicates']), 'design mismatch')
        roster.append(dict({k:r[k] for k in fields},predicates=r['predicates'],prompt=meta['instruction'],source=source))
    return dict(schema='atlas-outcome-plan-v1',ledger=LEDGER,hz=20,peers=peers,requests=roster)


def summary(doc):
    rows = doc['requests']
    counts = Counter(r['source'] for r in rows)
    expected = {'172/174':356,'177/182':304,'190/191':160,'244':484,'245':190}
    require(counts==expected and len({r['request_id'] for r in rows})==1494,'wrong design strata')
    return dict(roster=pin(doc),requests=len(rows),sources=dict(counts),policies={k:pin(p) for k,p in doc['peers'].items()},
                starts=len({r['start_id'] for r in rows}),meanings=len({r['semantic_id'] for r in rows}),
                workspaces=dict(Counter(r['arena'] for r in rows)))


def locked():
    raw = gzip.decompress((HERE/'plan.json.gz').read_bytes())
    doc = load(raw)
    require(encode(doc)+b'\n'==raw and summary(doc)==load((HERE/'design.json').read_bytes()),'changed registration')
    return doc


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--export',type=Path,help='optional: previously verified 262 requests.json')
    p.add_argument('--freeze',action='store_true')
    args = p.parse_args()
    doc = design(args.export)
    result = summary(doc)
    if args.freeze:
        with (HERE/'plan.json.gz').open('xb') as f:
            f.write(gzip.compress(encode(doc)+b'\n',mtime=0))
        with (HERE/'design.json').open('xb') as f:
            f.write(encode(result)+b'\n')
    require(doc==locked(),'changed assignment')
    print(result)
