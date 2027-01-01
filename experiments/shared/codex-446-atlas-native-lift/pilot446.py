"""Original 446 pilot frontier. One interrupted attempt stays missing, not zero or repeatable."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import native446 as a
from native446 import run, need, read, save, digest, source, sha, canonical

HERE = a.HERE
PIN = 'c715258f53f0e04b76f845b74b978056e77f99a3c625e189d266cc0c9a142096'
FAILED = '25669e6b318e657e5c7423fcc78f292c51c8af1160364f1fcdafef05e0201ddf'


def checkpoint(data):
    first = a.rows(data[1],'molmo','pilot')[0]
    need(digest(data[1]) == PIN and first['key'] == FAILED, 'different interruption')
    return dict(key=FAILED, model='molmo', role=0, request=first['request'], outcome=None,
                reason='host_guard_aborted_before_first_observation',
                files={'issued.spent':sha((canonical(FAILED)+'\n').encode('ascii')),
                       'reset.spent':sha(run.RESET), 'input.bddl':first['bddl']})


def remaining(plan, model):
    need(model in a.MODELS and digest(plan) == PIN, 'unrecognized policy or plan')
    jobs = [j for j in a.rows(plan,model,'pilot') if j['key'] != FAILED]
    need([j['role'] for j in jobs] == list(range(int(model=='molmo'),4)), 'wrong pilot frontier')
    return jobs


def original(data, store):
    folder = store/FAILED
    doc = checkpoint(data)
    need(folder.resolve(strict=True) == folder and all(x.is_file() and not x.is_symlink() for x in folder.iterdir())
         and {x.name:sha(x.read_bytes()) for x in folder.iterdir()} == doc['files'], 'changed interrupted attempt')
    return doc


def fresh(data, model, phase, store):
    need(phase == 'pilot' and store.resolve(strict=True) == store and store.is_dir() and
         not store.is_relative_to(a.ROOT), 'wrong scope')
    original(data,store)
    for j in remaining(data[1],model):
        folder = store/j['key']
        need(not folder.is_symlink() and not folder.exists(), 'reserved or attempted')


def assess(data, model, phase, doc):
    cat, plan = data
    need(phase == 'pilot' and set(doc) == {'plan','model','phase','interrupted','units'} and
         (doc['plan'],doc['model'],doc['phase']) == (PIN,model,phase) and
         canonical(doc['interrupted']) == canonical(checkpoint(data) if model == 'molmo' else None), 'wrong ledger')
    return [a.grade(cat['starts'][j['index']],j,plan['profiles'][model]['horizon'],u)
            for j,u in zip(remaining(plan,model),doc['units'],strict=True)]


def check(data, model, phase, store):
    cat, plan = data
    prior = original(data,store)
    units = [run.inspect(store/j['key'],cat['starts'][j['index']],j,plan['profiles'][model]['horizon'])
             for j in remaining(plan,model)]
    doc = dict(plan=PIN,model=model,phase=phase,interrupted=prior if model=='molmo' else None,units=units)
    assess(data, model, phase, doc)
    return doc


def card(data, load=a.opened):
    models, by_role, packets = {}, {}, {}
    for m in a.MODELS:
        doc = load(m,'pilot')
        items = assess(data,m,'pilot',doc)
        by_role[m] = {x['role']:x for x in items}
        for r,u in zip(items,doc['units'],strict=True):
            packet = u['stats']['queries'][0]['packet']
            need(packets.setdefault(r['role'],packet)==packet, 'different first policy packets')
        summary = a.summary(items)
        # Incomplete starts cannot enter either all-four or any-in-group denominators.
        if len(items)<4:
            summary.update(all_four=None, any_in_group=None, quartets=0)
        models[m] = dict(planned=4,missing=4-len(items),observed=summary)
    shared = sorted(set.intersection(*(set(d) for d in by_role.values())))
    need(shared == [1,2,3], 'unpaired')
    pair = {}
    for m in a.MODELS:
        sub = a.summary([by_role[m][i] for i in shared])
        pair[m] = {k:sub[k] for k in ('requests','episodes','first_grasp','stages','clock')}
    return dict(plan=PIN, expected=8, verified=7, rest_authorized=False, interrupted=checkpoint(data),
                paired_roles=shared, first_inputs=digest([packets[k] for k in shared]), paired=pair, models=models)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--expect')
    args = cli.parse_args()
    result = card(a.design())
    need(not args.expect or digest(result)==args.expect,'changed card')
    print(canonical(result))
    print(digest(result))
