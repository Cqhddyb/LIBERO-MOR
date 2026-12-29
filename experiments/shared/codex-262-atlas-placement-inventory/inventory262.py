"""Frozen Atlas placement census, not a score or a dispatch ledger."""
import argparse
import gzip
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / name) for name in ('codex-244-atlas-joint-breadth',
                'codex-245-atlas-native-complement', 'codex-258-atlas-smolvla-matched')]
import card244 as closed
import card245 as extra
import plan245
import schedule258 as prefix
from card244 import CAT, kit
from vla_diag_atlas_receipts import load, pin, require
from vla_diag_atlas_inventory import Inventory, coverage, encode, subset, units

SNAPSHOT = '7b5cf7b'
BASE = ROOT / 'codex-031-atlas'
MODELS = ('molmo','tbd')
PINS = ('701b8dcbe00e2dbc95845039d8cf216376207da8eb4a4164e8d01a36fdfb7923',
        '5f9c78663866426ea856378decefa1de0301e1821de1c171b5b69ede052be7c1',
        '66a8a1d6fc60643a2a7a1e2fea991ca767b1705ca7387658db9a2ad7b9b2e3d5',
        'fabf365dbb78ad85c02ba9e62ec2ab1d6dab12d373f73d622992de69d178a126',
        '12a5a3e512790b3d9411d5e775a55174d0e4588811359ab13280d48f00a6f311')


def read(path, expected):
    require(path.is_file() and not path.is_symlink(), 'missing or indirect input')
    raw = path.read_bytes()
    data = load(gzip.decompress(raw) if path.suffix == '.gz' else raw)
    require(pin(data) == expected, 'changed ' + path.name)
    return data


def small_inputs():
    # Include the same assignment on two surfaces, a second layout, two goals on
    # one start and a different receiver for the same short goal code.
    base = CAT.base.SCENES['main--alphabet_soup--butter']
    other = CAT.base.SCENES['living--alphabet_soup--butter']
    kit_rows = CAT.sources()
    same = kit_rows['shared'][0]
    low = next(r for r in kit_rows['low'] if r['start'] == same['start'])
    cases = [CAT.compile_entry(k,r)[0] for k,r in [('low',low),('shared',same),('sorting',kit_rows['sorting'][0])]]
    x = Inventory()
    for s,i,g in [(base,0,'ap'),(other,0,'ap'),(base,1,'ap'),(base,0,'ar')]:
        x.add(s.compile(i,g)[0], s.objects, 'original')
    for record in cases:
        x.add(record['task'], record['objects'], 'joint')
    require(cases[0]['task']['goal'] == cases[2]['task']['goal'] and
            cases[0]['task']['semantic_id'] != cases[2]['task']['semantic_id'], 'pilot receiver mismatch')
    return units(x.rows())


def candidate(x):
    data = load((BASE/'candidate.json').read_bytes())
    expected = 'e2c3d04e29535422dc631e8c48255d54ddda679d232d6393ccd81932dc4239b8'
    require(data['manifest_sha256'] == CAT.base.manifest_digest() == expected, 'different base bank')
    for t,_ in CAT.base.rows():
        x.add(t, CAT.base.SCENES[t['scene_id']].objects, 'base')
    require(len(x.tasks) == data['requests'] == 5400, 'changed candidate roster')
    for case,_ in CAT.catalog()[1]:
        x.add(case['task'], case['objects'], 'joint')


def completed(x):
    # Recompute the full 244 and 245 panels separately. The stale 233 shared
    # evidence is NOT the current roster. No outcome is imported into this card.
    plan = extra.roster()
    require(pin(plan245.schedule('full')) == extra.PLAN and
            pin(extra.recount()) == '0970bf7a5990acda2ba2338a73eee6e827db339772ca8c119490b60645ad9527',
            'unverified complement')
    ids = {p:plan['profiles'][p]['identity'] for p in MODELS}
    paired, by_start = {}, {}
    for r,_ in closed.selected('full'):
        t = r['task']
        rid = t['request_id']
        paired[rid] = '244'
        if r['layer'] != 'shared':
            require(r['layer'] in ('original','low'), 'unknown split')
            desc = (r['layer'], t['scene_id'], t['init'])
            require(by_start.setdefault(t['start_id'],desc) == desc, 'unmatched controls')
    require(len(paired) == 484 and len(by_start) == 205, 'incomplete closed panel')
    for r in plan['rows']:
        require(r['request'] not in paired, 'overlapping panels')
        paired[r['request']] = '245'
    for rid in plan['excluded']:
        x.exclude(rid)
    require(set(paired).isdisjoint(plan['excluded']) and set(paired) | set(plan['excluded']) ==
            {rid for rid,r in x.tasks.items() if 'joint' in r['frames']}, 'unaccounted design')
    for rid,source in paired.items():
        for p in MODELS:
            x.record(rid,p,ids[p],source)
    return ids, by_start


def singles(x, ids, controls):
    # Verify membership independently of who passed: 174/182 cover the same
    # six-task plans as 172/177; 190/191 cover identical low starts.
    small = read(BASE/'clean_panel.json','f8b38e521b5d087b4aafd6c22b7bfaf3817e759f11421f720fb7fada71c68620')
    ids['smol'] = small['card']['identity']
    graphs = read(ROOT/'codex-140-atlas-native-coverage/graphs.json',
                  'e0ad515899e2d90cd14d432b68adffb41c192f618ad553955e73f84a7feb9232')
    legacy = {'tbd':set(), 'smol':set()}
    for g in graphs:
        scene = CAT.base.SCENES[g['scene']]
        for p,seen in legacy.items():
            for i,goal in g[p+'_single']:
                rid = scene.compile(i,goal)[0]['request_id']
                require(rid not in seen and len(x.tasks[rid]['predicates']) == 1, 'duplicate legacy evidence')
                seen.add(rid)
    require(len(legacy['tbd']) == 96 and len(legacy['smol']) == 20 and
            legacy['smol'] <= legacy['tbd'], 'legacy single count')
    original = {}
    for folder,binding in [('codex-174-atlas-molmo-components',
            '92dcf29312d6d6828a0e11a48ba97259ef35c170efdc1fbb639ed8beaf9a989e'),
            ('codex-182-atlas-molmo-workspaces','cbe7da25591bdacbe277cc078f6f452434f0b0f82f1445c82da52c9afba5539c')]:
        plan = read(ROOT/folder/'plan.json',binding)
        require(plan['identity'] == ids['molmo'], 'different MolmoAct2 identity')
        for item in plan['starts']:
            key = (item['scene'],item['init'])
            require(key not in original, 'duplicate high start')
            original[key] = '172/174' if '174' in folder else '177/182'
    low = []
    for folder,model,binding in [('codex-190-atlas-low-policy-panel','molmo',
            'ba80eb853ae6e9b383b5f0f753a876a894a003b333ef4dd04d50a97b35640474'),
            ('codex-191-atlas-low-second-policy','tbd','b976dd4d431b7a2c7e20cba576b289915409ac9e9a5d198f9c37f6a931cf6851')]:
        plan = read(ROOT/folder/'plan.json',binding)
        require(plan['identity'] == ids[model] and tuple(plan['goals']) == CAT.base.ASSIGNMENTS,
                'changed low task or model')
        low.append(plan['starts'])
    require(low[0] == low[1] and len(low[0]) == 40 and
            {s['start'] for s in low[0]} == {s for s,v in controls.items() if v[0]=='low'} and
            set(original) == {(s,i) for k,s,i in controls.values() if k=='original'}, 'unmatched controls')
    for start,(layer,scene,i) in controls.items():
        graph = (CAT.base if layer == 'original' else CAT.low).SCENES[scene]
        for g in ('ap','ar','bp','br'):
            t = graph.compile(i,g)[0]
            require(t['start_id'] == start, 'single is not a control at this design start')
            if layer == 'low':
                x.add(t,graph.objects,'low_controls')
            for p in MODELS:
                x.record(t['request_id'],p,ids[p],original.get((scene,i),'190/191'))
    # A reused legacy row is a single piece of evidence, not an extra observation.
    for p,requests in legacy.items():
        for rid in requests:
            if p not in x.tasks[rid]['complete']:
                x.record(rid,p,ids[p],'140')
    prior = read(ROOT/'codex-191-atlas-low-second-policy/paired.json',
                 'a2a672e7f131403bf3a29e72569456140d2b39e671a1e229742a3739e211ee13')['clean_atlas']
    old = [r for r in x.rows() if r['complete'] and (len(r['predicates']) == 1 or
           (r['start_id'] in controls and r['goal'] in CAT.BRANCHES))]
    summary = units(old)
    require(all(prior[k] == summary[k] for k in prior.keys() & summary.keys()) and
            sum(len(r['complete']) for r in old) == prior['model_requests'], '191 union drift')


def partial(x, identity):
    # No directory glob: later waves, even if published, cannot change this snapshot.
    def inputs(part):
        _,files = kit.published(part)
        return {e['request']:load(files[e['path']+'/request.json']) for e in load(files['index.json'])['entries']}
    full = inputs('full')
    plan = prefix.assemble(inputs('pilot'),full)
    require(pin(plan) == '9b10c5be2823feb5cd1982afd32f8a234fba0d170c11735428501dbbf1b3e58a'
            and plan['identity'] == identity, 'wrong SmolVLA roster')
    for r in plan['protected']:
        x.record(r['ticket']['request'],'smol',identity,'257',partial=True)
    for part,binding in enumerate(PINS):
        rows = read(prefix.HERE/f'part-{part:02d}.json.gz',binding)
        require(prefix.recount(full,plan,part,rows)['ledger'] == binding, 'different group')
        for r in rows:
            x.record(r['ticket']['request'],'smol',identity,'258',partial=True)
    verified = {rid for rid,r in x.tasks.items() if r['partial']}
    require(len(verified) == 112 and verified < full.keys() and
            all(set(x.tasks[k]['complete']) == set(MODELS) for k in full), 'different native overlap')
    return dict(verified=units([x.tasks[k] for k in verified]),panel=len(full),
                missing_receipts=len(full)-len(verified),score=None)


def build():
    pilot = small_inputs()
    x = Inventory()
    candidate(x)
    identities,controls = completed(x)
    singles(x,identities,controls)
    progress = partial(x,identities['smol'])
    rows = x.rows()
    measured = [r for r in rows if r['complete']]
    def group(key):
        parts = sorted(set(map(key,measured)))
        return {p:units([r for r in measured if key(r)==p]) for p in parts}
    def panel(r):
        return 'single' if len(r['predicates']) == 1 else r['complete']['tbd']
    a,b = [{r['semantic_id'] for r in measured if panel(r)==name} for name in ('244','245')]
    return dict(schema='atlas-placement-inventory-v1', snapshot=SNAPSHOT, pilot=pilot, ledger=pin(rows),
                model_identities=x.profiles,
                base_candidate=units([r for r in rows if 'base' in r['frames']]),
                joint_control_design=units([r for r in rows if 'joint' in r['frames']]),
                camera_excluded=units([r for r in rows if r['camera_excluded']]),
                joint_measured=units([r for r in measured if 'joint' in r['frames']]),
                panels=group(panel), shared_joint_semantics=len(a & b), new_in_245=len(b-a),
                by_workspace=group(lambda r:r['arena']), completed=coverage(rows,identities),
                partial_smol=progress, including_partial=coverage(rows,identities,include_partial=True),
                new_policy_calls=0, new_trials=0, pooled_score=None, strict_ood=None, can_issue=False),rows


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,help='fresh evaluator-only directory')
    p.add_argument('--subset',type=Path,help='JSON list of independently verified measured request IDs')
    args = p.parse_args()
    doc,rows = build()
    require(encode(doc) == encode(load((HERE/'card.json').read_bytes())), 'changed evidence snapshot')
    result = doc if args.subset is None else subset([r for r in rows if r['complete']],load(args.subset.read_bytes()))
    if args.out:
        args.out.mkdir()
        for key,obj in [('requests',rows),('card',doc)]:
            with (args.out/(key+'.json')).open('xb') as f:
                f.write(encode(obj)+b'\n')
    print(encode(result).decode())
