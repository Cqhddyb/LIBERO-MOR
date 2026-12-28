"""Verify exported totals by directly grouping the original goals and policy rows."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2] / 'scripts'))
import vla_diag_atlas_joint_coverage as cli
from vla_diag_atlas_joint_coverage import catalog, need, digest, POLICIES


def recalc(data, rows, doc, cases):
    tasks = {r['task']['request_id']:r['task'] for r,_ in cases}
    reference = {r['task']['request_id']:r['evidence'] for r,_ in cases}
    by_model = {}
    for p in POLICIES:
        joined = {}
        for batch,panel in data['panels'][p].items():
            entries = panel['rows']
            if doc['scope'] == 'pilot':
                entries = ([r for r in entries if r['index'] in (0,17)] if batch=='shared' else entries[:2])
            for r in entries:
                task = tasks[r['request']]
                need(task['bddl_sha256'] == r['bddl'] and task['start_id'] == r['start'], 'source drift')
                if batch == 'shared' and not r['receipt']:
                    continue
                key = r['bddl'], r['seed']
                need(key not in joined, 'repeated evidence')
                joined[key] = r
        by_model[p] = joined
    area = {r['request'] for r in rows}
    need(len(area) == len(rows) and (area == tasks.keys() if doc['scope']=='full' else len(area)==8),
         'unexpected request roster')
    records = {k:(tasks[k]['bddl_sha256'], tasks[k]['seed']) for k in area}
    need(len(set(records.values())) == len(rows), 'BDDL collision')
    goal = {k:tuple(sorted(tuple(atom) for atom in tasks[k]['predicates'])) for k in area}
    measured = {p:{k for k,v in records.items() if v in by_model[p]} for p in POLICIES}
    need(all(len(measured[p]) == len(by_model[p]) for p in POLICIES), 'orphan trial')

    exact = set()
    comparisons = {}
    for k in set.union(*measured.values()):
        ref = reference[k]
        available = [b[records[k]] for b in by_model.values() if records[k] in b]
        require_same = [(v['trace'],v['end'],v['rgb']) for v in available]
        need(all(x == require_same[0] for x in require_same), 'unmatched policy inputs')
        bits = ''.join(str(int(ref[x]==available[0][x])) for x in ('trace','end'))
        comparisons[k] = bits
        if bits=='11':
            exact.add(k)

    def units(keys):
        return dict(requests=len(keys), starts=len({tasks[k]['start_id'] for k in keys}),
                    graphs=len({tasks[k]['scene_id'] for k in keys}), semantics=len({goal[k] for k in keys}),
                    workspaces=len({tasks[k]['arena'] for k in keys}))

    def check_counts(keys, card):
        x,y = (keys & measured[p] for p in POLICIES)
        sets = dict(tbd=x, molmo=y, either=x|y, both=x&y, neither=keys-(x|y))
        need(card['total'] == units(keys) and card['model_requests']==len(x)+len(y) and
             card['verified']=={k:units(v) for k,v in sets.items()}, 'coverage recount differs')

        need(card['exact_witness_reset'] == {k:units(v & exact) for k,v in sets.items() if k!='neither'} and
             card['trace_end_on_verified'] == {b:sum(comparisons[j]==b for j in x|y)
                                                for b in ('00','01','10','11')}, 'wrong witness comparison')
    check_counts(area,doc['coverage'])
    for field in ('workspace','layer'):
        for name, card in doc['by_'+field].items():
            check_counts({r['request'] for r in rows if r[field] == name},card)
    closed = {k for k,v in records.items() if v in by_model['tbd'] and 'first' in by_model['tbd'][v]}
    need(closed == {k for k,v in records.items() if v in by_model['molmo'] and 'first' in by_model['molmo'][v]}
         and units(closed) == doc['native_only']['population'], 'analysis set differs')
    need(doc['exact_gate_passed'] is (closed <= exact) and
         doc['exact_witness_score'] == (doc['native_only'] if closed <= exact else None), 'exact gate changed')
    goals = set(goal[k] for k in closed)
    groups = {g:{k for k in closed if goal[k]==g} for g in goals}
    repeats = [v for v in groups.values() if len(v)>1]
    for metric, stats in doc['native_only']['metrics'].items():
        sets = {}
        for p in POLICIES:
            hits = set()
            for k in closed:
                r = by_model[p][records[k]]
                seen = r['first'] != [None,None]
                final = r['last'] != [False,False]
                bit = dict(any_ever=seen,any_final=final,lost_all=seen and not final).get(metric, r.get(metric))
                need(type(bit) is bool,'non-boolean verdict')
                if bit:
                    hits.add(k)
            sets[p] = hits
            # Independently sum inverse goal-frequency weights over positive requests.
            value = sum((Fraction(1,len(goals)*len(groups[goal[k]])) for k in hits), Fraction(0))
            s = stats[p]
            never = sum(v.isdisjoint(hits) for v in repeats)
            every = sum(v <= hits for v in repeats)
            need(s['n']==len(closed) and s['yes']==len(hits) and s['unique']==len(goals) and
                 s['at_least_once']==len({goal[k] for k in hits}) and Fraction(**s['semantic_mean'])==value and
                 s['repeated']==dict(n=len(repeats),never=never,all=every,some=len(repeats)-never-every),
                 'weighted result differs')
        a,b = sets.values()
        need(stats['both']==len(a&b) and stats['neither']==len(closed-(a|b)), 'intersection differs')
    need(doc['shared_score'] is doc['whole_catalog_score'] is None, 'partial denominator')


def verify(part, write=False, folder=None):
    if part=='full':
        base, subset = cli.published('pilot')
    doc, rows = cli.report(part)
    if part=='full':
        by_id = {r['request']:r for r in rows}
        need(len(subset)==8 and all(by_id[r['request']] == r for r in subset), 'pilot drift')
    recalc(cli.source(),rows,doc,catalog.catalog()[1])
    if write:
        with (HERE / (part+'.json')).open('xb') as f:
            f.write(catalog.canonical(doc))
    need((doc,rows)==cli.published(part),'published report changed')
    if folder is not None:
        need(set(folder.iterdir())=={folder/'requests.json',folder/'summary.json'} and
             (folder/'requests.json').read_bytes()==catalog.canonical(rows) and
             (folder/'summary.json').read_bytes()==catalog.canonical(doc),'unexpected export')
    return doc


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('part',choices=('pilot','full'))
    ap.add_argument('--write',action='store_true')
    ap.add_argument('--folder',type=Path)
    doc = verify(**vars(ap.parse_args()))
    print(doc['scope'], digest(doc), doc['ledger'])
    print(json.dumps(doc['coverage'],sort_keys=True))
    print(json.dumps(doc['native_only'],sort_keys=True))
