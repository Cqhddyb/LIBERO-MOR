"""Evaluator-only Atlas joint placement events. No policy, simulator or external task files."""
import argparse
import json
from math import isfinite
from pathlib import Path
import re
import sys

if __package__:
    from . import vla_diag_atlas_catalog as catalog
else:
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import vla_diag_atlas_catalog as catalog

need = catalog.require
ATOMS = ('ap','ar','bp','br')
N = 560
WINDOW = 10


def bind(record):
    """Compile literal destinations from the registered graph, never from p/r alone."""
    layer = record['layer']
    m = record['task']
    target = m['goal']
    need(layer in ('sorting','low','shared') and type(m['init']) is int and m['init']==0 and
         target in (('ar-br',) if layer=='shared' else catalog.BRANCHES), 'unexpected task or layout')
    registry = catalog.sorting.SCENES if layer=='sorting' else catalog.low.SCENES
    name = m['scene_id']
    need(name in registry,'wrong scene for this family')
    scene = catalog.shared.scene(name) if layer=='shared' else registry[name]
    compiled,_ = scene.compile(0,target)
    need(record['objects']==list(scene.objects) and catalog.base.canonical(compiled)==catalog.base.canonical(m)
         and m['predicates']==catalog.atoms(scene.objects,target),'request, entity or predicate mismatch')
    bodies = tuple(map(catalog.base.inst,scene.objects))
    receivers = {p[2].removesuffix('_contain_region') for p in m['predicates']}
    need(receivers==set(bodies[3:4] if layer=='shared' else bodies[2:4]),'unrecognized destination')
    return bodies,tuple(target.split('-')),set(bodies[2:])-receivers


def _columns(d,keys,maximum):
    need(type(d) is dict and set(d)==set(keys) and all(type(v) is str and
         re.fullmatch(f'[0-{maximum}]{{{N}}}',v) for v in d.values()),'bad event alphabet, duration or bodies')


def _streak(bits):
    i = bits.find('1'*WINDOW)
    return (None if i<0 else i+WINDOW), bits.endswith('1'*WINDOW)


def _local(wanted,atoms,fingers):
    pairs = [_streak(''.join('1' if code=='3' and mask=='0' else '0' for code,mask in
                              zip(atoms[key],touch,strict=True))) for key,touch in zip(wanted,fingers,strict=True)]
    return dict(first=[p[0] for p in pairs],last=[p[1] for p in pairs])


def packed_local(record,packed):
    """190/191: bit 2 is a target-touch flag, not a five-body contact observation."""
    _,wanted,_ = bind(record)
    need(record['layer']=='low','wrong archive format')
    _columns(packed,ATOMS,7)
    fingers = {k:''.join(str(int(v)>>2) for v in seq) for k,seq in packed.items()}
    need(all(fingers[o+'p']==fingers[o+'r'] for o in 'ab'),'conflicting target contact bits')
    atoms = {k:''.join(str(int(v)&3) for v in seq) for k,seq in packed.items()}
    return _local(wanted,atoms,[fingers[k] for k in wanted])


def _impact(c,other,fingers):
    need(type(c) is dict and set(c)=={'by_body','contact_ticks','minimal_effect'} and
         type(c['by_body']) is dict and set(c['by_body'])==other,'wrong collateral scope')
    ticks = c['contact_ticks']
    need(type(ticks) is int and 0<=ticks<=N,'invalid bystander contact count')
    union = set()
    extra = 0
    for k,b in c['by_body'].items():
        need(type(b) is dict and set(b)=={'contact_ticks','max_mm','max_deg','within_limits'} and
             all(type(b[x]) in (float,int) and isfinite(b[x]) and b[x]>=0 for x in ('max_mm','max_deg'))
             and b['max_deg']<=180,'invalid bystander displacement')
        touch = {t for t,mask in enumerate(fingers[k]) if mask!='0'}
        count = b['contact_ticks']
        need(type(count) is int and len(touch)<=count<=ticks and
             b['within_limits'] is (max(b['max_mm'],b['max_deg'])<=10+1e-9),'inconsistent bystander record')
        union.update(touch)
        extra += count-len(touch)
    # Contacts known to be simultaneous cannot occupy two different ticks.
    need(len(union)<=ticks<=len(union)+extra,'impossible union of contacts')
    minimal = ticks<=2 and all(v['within_limits'] for v in c['by_body'].values())
    need(c['minimal_effect'] is minimal,'inconsistent light-contact verdict')
    return minimal,union


def score(record,streams):
    """Use full observations, with no action order or scripted grasp prerequisites."""
    names,wanted,other = bind(record)
    need(type(streams) is dict and set(streams)=={'atoms','fingers','collateral'},'incomplete event streams')
    atoms,f = streams['atoms'],streams['fingers']
    _columns(atoms,ATOMS,3)
    _columns(f,names,3)
    minimal,union = _impact(streams['collateral'],other,f)
    ok = [all(c in '13' for c in pair) for pair in zip(*(atoms[k] for k in wanted),strict=True)]
    clean = ''.join('1' if yes and all(seq[i]=='0' for seq in f.values()) else '0' for i,yes in enumerate(ok))
    first,strict = _streak(clean)
    followed = first is not None and first+20<=N
    free = all(f[k].endswith('0'*WINDOW) for k in names[:2])
    other_run3 = any(i+1 in union and i+2 in union for i in union)
    return dict(strict=strict,first_strict=first,followed=followed,
                strict20=clean[first:first+20]=='1'*20 if followed else None,
                lost=not strict if first is not None else None,
                tolerant=all(ok[-WINDOW:]) and free and minimal,other_run3=other_run3,
                supported=all(atoms[k].endswith('3'*WINDOW) for k in wanted),
                reversed_predicate=any(v in '13' for k in set(ATOMS)-set(wanted) for v in atoms[k][-WINDOW:]),
                local=_local(wanted,atoms,[f[k] for k in names[:2]]))


def _unique(pairs):
    obj = dict(pairs)
    need(len(pairs)==len(obj),'duplicate key')
    return obj


def evaluate(request,packet):
    need(type(request) is str and type(packet) is dict and set(packet)=={'request','streams'} and
         packet['request']==request,'wrong scheduled request')
    matches = [r for r,_ in catalog.catalog()[1] if r['task']['request_id']==request]
    need(len(matches)==1,'request not in witnessed catalog')
    record = matches[0]
    return dict(request=request,predicates=record['task']['predicates'],events=score(record,packet['streams']))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('packet',type=Path)
    cli.add_argument('--request',required=True,help='scheduled ID from a separate trusted roster')
    args = cli.parse_args()
    print(json.dumps(evaluate(args.request,json.loads(args.packet.read_bytes(),object_pairs_hook=_unique)),
                     sort_keys=True,allow_nan=False))
