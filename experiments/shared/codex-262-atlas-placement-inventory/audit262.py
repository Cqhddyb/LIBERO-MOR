"""Independent grouping by slots, assets and predicates, not IDs or goal codes."""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent


def require(ok):
    if not ok:
        raise ValueError('inconsistent export')


def read(path):
    def strict(pairs):
        result = dict(pairs)
        require(len(result)==len(pairs))
        return result
    return json.loads(path.read_bytes(), object_pairs_hook=strict)


def check(rows, summary):
    graphs, starts, tasks = set(),set(),set()
    occurrences = defaultdict(set)
    for r in rows:
        arena = r['arena']
        graph = (arena,tuple(r['objects']))
        graphs.add(graph)
        starts.add((arena,r['seed'],r['physical_sha256']))
        meaning = frozenset(tuple(p) for p in r['predicates'])
        tasks.add((graph,meaning))
        occurrences[meaning].add(arena)
    spectrum = Counter(str(len(s)) for s in occurrences.values())
    require(summary == dict(workspaces=len({r['arena'] for r in rows}),graphs=len(graphs),starts=len(starts),
                            scene_tasks=len(tasks),semantics=len(occurrences),requests=len(rows),
                            goals_by_number_of_workspaces=dict(spectrum)))


def audit(folder):
    rows = read(folder/'requests.json')
    doc = read(HERE/'card.json')
    require(doc == read(folder/'card.json') and len({r['request_id'] for r in rows}) == len(rows))
    raw = json.dumps(rows,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    require(sha256(raw).hexdigest() == doc['ledger'])
    for mode in ('completed','including_partial'):
        tab = doc[mode]
        policies = sorted(tab['by_model'])
        def mask(r):
            m = set(r['complete'])
            return m if mode=='completed' else m.union(r['partial'])
        check([r for r in rows if mask(r)],tab['union'])
        require(sum(len(mask(r)) for r in rows)==tab['model_requests'])
        for n in range(1,len(policies)+1):
            for combo in combinations(policies,n):
                scope = [r for r in rows if set(combo)<=mask(r)]
                check(scope,tab['by_model' if n==1 else 'same_request']['+'.join(combo)])
    check([r for r in rows if 'base' in r['frames']],doc['base_candidate'])
    check([r for r in rows if 'joint' in r['frames']],doc['joint_control_design'])
    check([r for r in rows if r['camera_excluded']],doc['camera_excluded'])
    check([r for r in rows if r['partial']],doc['partial_smol']['verified'])
    actual = [r for r in rows if r['complete']]
    for w,summary in doc['by_workspace'].items():
        check([r for r in actual if r['arena']==w],summary)
    check([r for r in actual if len(r['predicates'])==2],doc['joint_measured'])
    check([r for r in actual if len(r['predicates'])==1],doc['panels']['single'])
    observed = {}
    for panel in ('244','245'):
        group = [r for r in actual if r['complete'].get('molmo')==panel]
        check(group,doc['panels'][panel])
        observed[panel] = {frozenset(map(tuple,r['predicates'])) for r in group}
    require(len(observed['245'] - observed['244'])==doc['new_in_245'] and
            len(observed['245'] & observed['244'])==doc['shared_joint_semantics'])
    return rows


def rebuild_singles(rows):
    """Use original receipt readers (additional NumPy/Pillow dependencies)."""
    sys.path[:0] = [str(HERE.parent/name) for name in ('codex-233-atlas-native-joint-coverage',
                                                      'codex-140-atlas-native-coverage')]
    import source233 as source
    import coverage140 as history
    history.check()
    reference = source.original
    left,first,_ = reference.sources()
    report,_,second,_ = reference.collect(reference.first.load(reference.HERE))
    require(report['complete'] and report['bindings']==read(reference.HERE/'card.json')['bindings'])
    expected = defaultdict(set)
    # Historical originals overlap the first and complementary high panels.
    for name,keys in [('smol',history.old.request_set(history.old.smol.inputs()[0]['plan'])),
                      ('tbd',history.old.policies()[0])]:
        for scene,i,goal in keys:
            expected[name].add(history.bank.SCENES[scene].compile(i,goal)[0]['request_id'])
    for name,panels in [('tbd',left),('molmo',(first,second))]:
        for plan,pin,data in panels:
            require(source.components.score(plan,pin,data)['complete'])
            tasks = source.components.index(plan,pin)
            for item in data['rows']:
                trial,n,_ = tasks[item['result']['key']]
                if n==280:
                    expected[name].add(trial.scene.compile(trial.init,trial.goal)[0]['request_id'])
    low = source.pack.previous
    for name,(_,items) in [('molmo',low.original.recount()),('tbd',low.original.recount(low.p,low.PLAN,low.PILOT))]:
        for trial in items:
            if trial.budget==280:
                expected[name].add(trial.scene.compile(trial.init,trial.goal)[0]['request_id'])
    for name,ids in expected.items():
        require(ids=={r['request_id'] for r in rows if name in r['complete'] and len(r['predicates'])==1})
    return {k:len(v) for k,v in expected.items()}


if __name__=='__main__':
    if len(sys.argv) not in (2,3) or sys.argv[2:] not in ([],['--sources']):
        raise SystemExit('audit262.py EXPORTED_DIRECTORY [--sources]')
    data = audit(Path(sys.argv[1]))
    print('verified export; measured requests',sum(bool(r['complete']) for r in data))
    if sys.argv[2:]:
        print('verified historical single requests',rebuild_singles(data))
