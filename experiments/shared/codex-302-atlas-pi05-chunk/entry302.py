"""Verify a new, unissued Atlas policy namespace; never use this as a launch ticket."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent/'codex-257-atlas-policy-entry'
OTHER = HERE.parent/'codex-260-atlas-cogact-single-view'
sys.path[:0] = [str(HERE.parents[2]/'scripts'),str(BASE)]
import audit257 as catalog
import vla_diag_atlas_entry as entry
from vla_diag_atlas_receipts import pin, load, require, trial_key

IDENTITY = dict(policy='d9104dfdea46eca2fadf05ec7fc478b19d39b19aa8dfda0e6adedcd6d6b6efac',
                adapter='4611101f92a36592f40daad2c2e169a3dca3a08103314900faedb1e2e858cbfb',reset_seed=60500)
GATE = 'fbaa42ea6e376f950233af0f36aaf35c7ad486fa443ce4f0df627667f5a9d37f'


def read(folder,name):
    return load((folder/name).read_bytes())


def report():
    catalog.pinned(HERE.parents[2]/'scripts/vla_diag_pi05_chunk.py',IDENTITY['adapter'])
    receipt = read(HERE,'gate.json')
    require(pin(receipt)==GATE and receipt['checks']['all_active'] is True and receipt['checks']['score'] is None,
            'policy gate')
    pilot,full = (entry.inventory(name) for name in ('pilot','full'))
    catalog.subset(pilot,full)
    prior = read(BASE,'entry.json')
    cog = read(OTHER,'entry.json')
    require(pin(prior)==cog['parent']=='48162d6b2ab8395985c1704ead661b14fd1ab8be915a4aac7592aab834b3b639' and
            prior['models']['pi05']['decision']=='candidate', 'catalog changed')
    refs = entry.native.source()['profiles']
    old = [(refs[v]['identity'],prior['models'][k]['referenced']['keys']) for k,v in catalog.EXISTING.items()]
    old.extend((r['identity'],r['full_keys']) for r in (prior['smol'],cog))
    blocked = set()
    for identity,expected in old:
        keys = entry.index_keys(full,identity)
        require(pin(keys)==expected, 'different prior keys')
        blocked.update(keys.values())
    require(len(blocked)==1640,'reference collision')
    matrix = entry.preview(full,IDENTITY,blocked)['keys']
    jobs = []
    for index,(request,row) in enumerate(full.items()):
        require(trial_key(row['task'],IDENTITY)==matrix[request],'key drift')
        if request in pilot:
            jobs.append(dict(index=index,request=request,key=matrix[request]))
    require([j['request'] for j in jobs]==list(pilot) and len(jobs)==12,'pilot drift')
    return dict(schema='atlas-pi05-entry-v1',full=entry.FULL,pilot=entry.PILOT,gate=GATE,identity=IDENTITY,
                jobs=jobs,full_keys=pin(matrix),reserved_other_keys=len(blocked),uses_proprio=False,
                policy_views=['agentview','robot0_eye_in_hand'],uses_language=True,model_horizon=10,
                execution_horizon=5,calls_per_full_episode=112,authorized=False,policy_episodes=0,score=None)


if __name__=='__main__':
    require(sys.argv[1:] in ([],['--freeze']),'unexpected option')
    result = report()
    if sys.argv[1:]:
        (HERE/'entry.json').open('x',encoding='utf8',newline='\n').write(json.dumps(result,sort_keys=True,indent=2)+'\n')
    require(pin(result)==pin(read(HERE,'entry.json')),'preview changed')
    print(pin(result), result['full_keys'], 'not issued')
