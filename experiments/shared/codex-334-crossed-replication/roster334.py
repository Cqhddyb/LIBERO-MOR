"""Build the two evaluation designs without looking at participant outcomes."""
from collections import defaultdict
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
sys.path[:0] = [str(HERE), str(HERE.parents[2]/'scripts'), str(SHARED/'codex-300-rua-live-split')]
from crossed334 import pin, load, save, require, design, VERSION
import vla_diag_atlas_outcomes as native
import plan300 as questions

BASE = SHARED/'codex-278-atlas-outcome-coverage'
ATLAS = '4c572ffe7338d5bd293e898eade8fc927115579da34744743e27577789dd9f54'
GRAPH = 'e2f7df5a1e423a2c508dba464daf62acd36c7521f5694947131dc2e4d0ebec87'
QUESTIONS = '6aa027a73ea36d866242928a075866aceb8075acd79cd20071e074cae3c6ef5a'
BRANCHES = ('ap-br', 'ar-bp')


def atlas():
    graph = load(SHARED/'codex-298-atlas-partner-triangle'/'plan.json')
    require(pin(graph) == GRAPH and len(graph['excluded']) == 12, 'different screening')
    plan = load(BASE/'plan.json.gz')
    requests = native.index(plan, ATLAS)
    rows = []
    for level in graph['levels']:
        receiver, symbol = level['receiver'], level['symbol']
        for scene in level['edges']:
            surface, a, b = scene.split('--')
            ids, words, starts = [], [], set()
            for side, obj in zip('ab', (a,b), strict=True):
                rid = f"atlas-transfer-v1--{scene}--s{level['layout']}--{side}{symbol}"
                r = requests[rid]
                relation = 'on' if receiver == 'plate' else 'in'
                require(level['room'] == surface == r['arena'] and scene == r['scene_id'] and
                        r['predicates'] == [[relation,obj+'_1',receiver+('_1' if relation=='on' else '_1_contain_region')]] and
                        r['source'] in ('172/174','177/182'), 'changed object, predicate or surface')
                ids.append(rid)
                words.append(pin(r['prompt']))
                starts.add(pin([r['start_id'],r['seed'],r['physical_sha256']]))
            start, = starts
            rows.append(dict(objects=[a,b],surface=surface,task=receiver,reset=start,text=words,ids=ids))
    require(len(rows)==306 and len({r['reset'] for r in rows})==153, 'incomplete native panel')
    return dict(schema=VERSION,track='native',peers=['tbd','molmo'],parent=pin([GRAPH,ATLAS]),rows=rows)


def rua():
    q = questions.public()
    require(pin(q) == QUESTIONS, 'wrong question order')
    import audit293 as ctrl
    import seal293
    bank = ctrl.load(ctrl.HERE/'rest.json.gz',seal293.REST)
    # Only ticket headers from the old physical trajectories. Never derive a row from success.
    tickets = [v['ticket'] for v in bank]
    require(len(tickets)==1168, 'incomplete ticket archive')
    groups = defaultdict(dict)
    for i,x in enumerate(q[16:]):
        t = tickets[(i//2)*4]
        kind, surface, a, b = t['scene'].split('--')
        labels = ['black bowl' if o=='akita_black_bowl' else o.replace('_',' ') for o in (a,b)]
        require(kind=='two-bins' and labels==x['objects'] and x['slot']==t['slot'] and x['reset']==t['reset']
                and x['initial']==t['branch'] and x['prefix']==t['source']['prefix'] and x['goal'] in BRANCHES
                and x['handback']==t['handback'] and x['index']==i+16,'different transfer slot or prefix')
        u = groups[a,b,surface,x['goal'],x['reset']]
        require(x['initial'] not in u,'repeated initial')
        u[x['initial']] = x
    rows = []
    for (a,b,surface,task,reset),u in sorted(groups.items()):
        first, second = (u[k] for k in BRANCHES)
        require(first['prompts']==second['prompts'] and first['rgb']!=second['rgb'] and
                first['prefix']!=second['prefix'], 'not two deliveries of one instruction')
        rows.append(dict(objects=[a,b],surface=surface,task=task,reset=reset,
                         text=[pin(first['prompts'])]*2,ids=[first['question'],second['question']]))
    require(len(rows)==292 and len({r['reset'] for r in rows})==146, 'incomplete RUA panel')
    return dict(schema=VERSION,track='rua',peers=['boolean','named'],
                parent=pin([QUESTIONS,questions.PARENT]),rows=rows)


def build():
    plans = [atlas(), rua()]
    for p in plans:
        print(p['track'],pin(p),design(p,pin(p))[1])
    return plans


if __name__=='__main__':
    require(sys.argv[1:] in (['--write'],['--verify']), 'use --write or --verify')
    for plan in build():
        path = HERE/(plan['track']+'-plan.json.gz')
        if sys.argv[1:] == ['--write']:
            save(path,plan)
        require(pin(load(path))==pin(plan), 'plan mismatch')
