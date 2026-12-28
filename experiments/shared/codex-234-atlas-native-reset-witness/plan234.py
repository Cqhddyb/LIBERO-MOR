"""Build controls from exact native reset commitments, never from policy success labels."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / 'codex-189-atlas-low-robot-witness'),str(HERE.parents[2] / 'scripts')]
import run189 as prior
from run189 import bank, encode, need, read, save, sha, w
import vla_diag_atlas_joint_coverage as native

SOURCE = 'e3e06514026128dcff7c9562e021b1d6b156e3cc63b150c4282c0fbc48ad9081'
VERSION = 'atlas-native-reset-witness-v1'


def schedule():
    card, ledger = native.published('full')
    need(sha(encode(card)) == SOURCE and card['exact_witness_score'] is None, 'different evidence snapshot')
    panel = native.source()['panels']
    by_id = {p:{r['request']:r for g in ('first','next') for r in panel[p][g]['rows']} for p in native.POLICIES}
    old = native.catalog.catalog()[1]
    refs, controls = set(), []
    pilots = {}
    for d,(case,_) in zip(ledger,old,strict=True):
        t, witness = case['task'],case['evidence']
        need(d['request']==t['request_id'], 'catalog reordered')
        refs.add(witness['witness'])
        if d['group'] not in ('first','next'):
            continue
        a,b = [by_id[p][d['request']] for p in native.POLICIES]
        need(d['witness_match']==dict(trace=False,end=False) and case['layer']=='original'
             and a['end']!=witness['end'] and a['trace']!=witness['trace'] and
             all(a[k]==b[k] for k in ('trace','end','rgb','bddl','semantic','seed','request','start')),
             'not a discordant two-policy start')
        j = dict(scene=d['scene'], init=t['init'], goal=t['goal'], start=d['start'], seed=d['seed'],
                 request=d['request'], bddl=d['bddl'], semantic=d['semantic'], old=witness['witness'],
                 trace=a['trace'], end=a['end'], native_input=d['native_input'])
        j['key'] = w.identity(j,j['goal'])
        controls.append(j)
        pilots.setdefault(d['workspace'], d['start'])
    need(len(refs)==680 and len(controls)==330 and len({r['key'] for r in controls}-refs)==330
         and set(pilots)==set(bank.ARENAS), 'repeated action plan')
    need({r['request'] for r in controls} == by_id['tbd'].keys() == by_id['molmo'].keys(), 'not all native starts')
    return dict(schema=VERSION, parent=SOURCE, controller=sha(encode(prior.LOCK)),
                assets=read(prior.g.HERE / 'plan.json')['assets'], stack=prior.prior()['stack'],
                pilot_starts=list(pilots.values()), jobs=controls)


if __name__=='__main__':
    doc = schedule()
    if sys.argv[1:] == ['--freeze']:
        save(HERE / 'plan.json',doc)
    need(encode(doc)==encode(read(HERE / 'plan.json')),'changed roster')
    print(sha(encode(doc)),len(doc['jobs']), doc['pilot_starts'])
