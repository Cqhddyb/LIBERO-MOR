"""Parse each exported episode, recover the component identities and recount coverage independently."""
from collections import Counter,defaultdict
from io import BytesIO
from pathlib import Path
import sys
import zipfile

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/'codex-236-atlas-native-start-kit'),str(HERE.parent/'codex-222-atlas-pack-policies'),
                str(HERE.parents[2]/'scripts')]
import audit236
from audit236 import audit231,gate,need
import independent222 as pack
from independent222 import pin,read
import vla_diag_atlas_joint_coverage as native


def components(part,model):
    result = {}
    plan = pack.roster()
    refs = {j['index']:j for j in plan['jobs']}
    for n in range(-1,0 if part=='pilot' else 6):
        name = 'pilot.json' if n<0 else f'shard{n}.json.gz'
        for r in read(pack.HERE/(model+'-'+name)):
            i = r['ticket']['index']
            j = refs[i]
            got = pack.receipt(plan,model,i,r)
            obs = j['proof']
            row = {k:obs[k] for k in ('seed','trace','end','rgb','start')}
            row.update(bddl=j['bddl'],semantic=j['semantic'],strict=got['flags']['strict'],tolerant=got['flags']['tolerant'])
            streams = r['physical']['streams']
            placed = []
            for obj,code in zip(obs['scene'].split('--')[2:],('ar','br'),strict=True):
                yes = [tick=='3' and contact=='0' for tick,contact in
                       zip(streams['atoms'][code],streams['fingers'][obj+'_1'],strict=True)]
                placed.append(pack.window(yes)[:2])
            row.update(first=[p[0] for p in placed],last=[p[1] for p in placed])
            need(j['request'] not in result,'duplicate shared answer')
            result[j['request']] = row
    need(len(result)==(2 if part=='pilot' else 74),'incomplete shared panel')
    return result


def independent(rows):
    stats = {metric:native.breadth((e['semantic'],e['workspace'],e[metric]) for e in rows)
             for metric in ('strict','tolerant','any_ever','any_final','lost_all')}
    repeat = defaultdict(list)
    for row in rows:
        repeat[row['semantic']].append(row['placed'])
    same,alternating = 0,0
    for groups in repeat.values():
        if len(groups)<2 or not all(groups):
            continue
        seen = Counter(k for ends in groups for k in ends)
        if max(seen.values())==len(groups):
            same+=1
        else:
            alternating+=1
    return dict(starts=len({r['start'] for r in rows}),metrics=stats,
                common_placement=dict(eligible=same+alternating,same=same,different_only=alternating))


def verify(card,archive,banks):
    part = card['part']
    origin,policies = audit236.sources(part)
    shared = {model:components(part,model) for model in policies}
    refs = read(audit231.HERE/'sources.json.gz')['panels']['shared']
    for source in refs:
        key = source['request']
        if key in shared['tbd']:
            need(key not in origin and key in shared['molmo'],'changed subset')
            origin[key] = source
    measured = {model:{} for model in policies}
    with zipfile.ZipFile(BytesIO(archive)) as kit:
        index = gate.load(kit.read('kit/index.json'))
        need(gate.digest(archive)==card['kit']['zip_sha256'] and
             gate.digest(kit.read('kit/index.json'))==card['kit']['index'],'unbound kit')
        need(len(index['entries'])==len(origin) and {e['request'] for e in index['entries']}==origin.keys(),
             'different physical schedule')
        units,by_id = [],{}
        for j,ref in enumerate(index['entries']):
            path = f'kit/{j:04d}/'
            key = ref['request']
            rec = gate.load(kit.read(path+'request.json'))
            source = origin[key]
            room,objects,goal,start = audit231.inspect(rec,kit.read(path+'episode.bddl').decode(),source)
            units.append((room,objects,goal,start))
            need(by_id.setdefault(source['start'],start)==start,'one ID, two starts')
            for model in measured:
                common = key in shared[model]
                r = (shared if common else policies)[model][key]
                gate.admit(rec,{k:r[k] for k in ('bddl','seed','trace','end','rgb')})
                need(r['semantic']==source['semantic'] and r['start']==source['start'],'policy request mismatch')
                final = sorted(tuple(p) for flag,p in zip(r['last'],rec['task']['predicates'],strict=True) if flag)
                ever = next((True for t in r['first'] if t is not None),False)
                measured[model][key] = dict(semantic=source['semantic'],workspace=room,start=r['start'],
                    group='shared' if common else 'split',strict=r['strict'],tolerant=r['tolerant'],
                    placed=final,any_ever=ever,any_final=bool(final),lost_all=ever and not final)
    counts = dict(requests=len(units),starts=len({s for _,_,_,s in units}),workspaces=len({x[0] for x in units}),
                  graphs=len({x[:2] for x in units}),semantics=len({x[2] for x in units}),
                  object_pairs=len({x[1][:2] for x in units}),graph_assignments=len({x[:3] for x in units}))
    need(counts==index['counts']==card['kit']['counts'] and pin(measured)==pin(banks),'physical or event mismatch')
    for name,source in measured.items():
        for group in ('all','split','shared'):
            sample = [r for r in source.values() if group=='all' or r['group']==group]
            need(pin(independent(sample))==pin(card['policies'][name]['coverage'][group]), 'different recount')
    for k,cell in card['paired'].items():
        a,b = [{i for i,r in measured[m].items() if r[k]} for m in ('molmo','tbd')]
        need(cell==dict(n=len(units),left_only=len(a-b),right_only=len(b-a),both=len(a&b),
                        neither=len(units)-len(a|b)),'wrong paired counts')
