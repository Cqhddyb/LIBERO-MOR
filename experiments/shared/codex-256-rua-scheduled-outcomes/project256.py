"""Bind the complete, already verified 150 episodes to a scheduled-outcome card."""
from pathlib import Path
import argparse
import gzip
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/'codex-150-rua-live-budget'),str(HERE.parents[2]/'scripts')]
import card150 as source
import vla_diag_rua_scheduled as paired
from vla_diag_rua_scheduled import digest,need,read

GRID = '6166c94f810a779155b7002f8b540f0ca06588def28c7ea7361926622b151f35'
CARD = 'c2ffffd8e4929b3e4b7c9cb8b5c0b115c9726c403c22b3f6c4ad619f1c9cdbb9'
SERVICE = {'repeat':'left','cache':'right'}


def program(module):
    return source.sha(Path(module.__file__).read_bytes().replace(b'\r\n',b'\n'))


def plan_for(split):
    grid = source.exam.grid()
    need(source.exam.GRID == GRID and split in ('development','transfer'), 'source allocation')
    shared = digest(dict(split=split,grid=GRID,worker=source.exam.PARENT,mode=source.exam.MODE,
                         host=program(source.exam),rollout=program(source.exam.live),
                         runtime=program(source.r),clock='lockstep-through-final-report'))
    judge = digest([program(m) for m in (source,source.bank.runner,source.bank)])
    arms = {side:digest(dict(shared=shared,camera=service)) for service,side in SERVICE.items()}
    selected = grid[:4] if split == 'development' else grid[4:]
    pairs = []
    for a,b in zip(selected[::2],selected[1::2],strict=True):
        def basis(item):
            return {k:v for k,v in item.items() if k not in ('slot','key','camera')}
        need(basis(a) == basis(b) and a['camera'] != b['camera'], 'not a matched service experiment')
        keys = {SERVICE[s['camera']]:s['key'] for s in (a,b)}
        pairs.append(dict(case=digest(basis(a)), first=SERVICE[a['camera']], **keys))
    return dict(version=paired.VERSION,shared=shared,judge=judge,pairs=pairs,**arms,
                horizon=280,hz=20,limit_ns=14_000_000_000,cameras=2)


def project(split,plan,original):
    # The original reader verifies clock, identity, all executed commands and replay
    # before supplying the strict label. Never use the unexecuted reference suffix.
    data = (source.skill.read(source.HERE/'pilot.json') if split == 'development' else
            json.loads(gzip.decompress((source.HERE/'transfer.json.gz').read_bytes())))
    need(source.sha(source.encode(data)) == original['ledger'], 'substituted raw evidence')
    rows = []
    for i,(item,verified) in enumerate(zip(data['rows'],original['rows'],strict=True)):
        cost = verified['cost']
        spec = item['physics']['spec']
        side = SERVICE[verified['mode']]
        need(cost['key'] == spec['key'] and verified['slot'] == spec['slot'] and
             verified['mode'] == spec['camera'], 'source identity')
        if cost['ticks'] < 280:
            need(verified['end'] in ('sensor_expired','actuation_expired') and cost['strict'] is None,
                 'not a confirmed deadline cutoff')
        else:
            need(cost['final'] is not None, 'no measured control clock')
        rows.append(dict(case=plan['pairs'][i//2]['case'],service=plan[side],judge=plan['judge'],
                         shared=plan['shared'],evidence=source.sha(source.encode(item)),cost=cost,
                         control_ns=cost['final']['control_ns'] if cost['final'] else None,
                         direct_ticks=verified['direct'],grants=verified['grants'],returns=verified['returns']))
    return dict(plan=paired.roster(plan),rows=rows)


def build():
    plans = {split:plan_for(split) for split in ('development','transfer')}
    original = source.check()
    need(source.sha(source.encode(original)) == CARD and original['grid'] == GRID, 'earlier card changed')
    out = {}
    for split,plan in plans.items():
        previous = original[split]
        ledger = project(split,plan,previous)
        card = paired.score(plan,ledger,plan_pin=digest(plan),ledger_pin=digest(ledger))
        for svc,side in SERVICE.items():
            need(card[side]['clock'] == previous[svc]['clock'], 'clock changed in projection')
        out[split] = dict(plan=plan,ledger=ledger,card=card)
    return out


def verify(write=False):
    doc = build()
    for split,result in doc.items():
        for key,v in result.items():
            path = HERE/f'{split}-{key}.json'
            if write:
                with path.open('x',encoding='utf-8',newline='\n') as f:
                    json.dump(v,f,sort_keys=True,allow_nan=False,separators=(',',':'))
                    f.write('\n')
            need(digest(read(path)) == digest(v), 'public artifact differs from source')
            print(split,key,digest(v))
        print(result['card']['paired'])
    return digest(doc)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write',action='store_true')
    print(verify(ap.parse_args().write))
