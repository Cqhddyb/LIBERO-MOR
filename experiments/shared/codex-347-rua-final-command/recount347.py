"""Second reader: match command hashes directly, decode measured streams, then read actual choices.

This checks counts, not the original execution. Only the old four-reset pilots are read.
"""
import gzip
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
GOALS = ('ap-br','ar-bp')
METRICS = ('strict','low_impact','witnessed')
PEERS = {'2B':('codex-329-rua-tabletop-small-peer','45328299b501dc7fd9c95634c1e0853c2b01139b3ea196b055b708daebac9fd2'),
         '8B':('codex-330-rua-tabletop-paired-peers','4cac5d552183cbd50982a28f55050a3de4f2fbc31e1b2aa50944acd3f65da4af')}


def need(condition):
    if not condition:
        raise ValueError('independent evidence or arithmetic mismatch')


def pin(doc):
    return hashlib.sha256(json.dumps(doc,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def load(file,expected):
    doc = json.loads(gzip.decompress((HERE.parent/file).read_bytes()))
    need(pin(doc)==expected)
    return doc


def physical():
    native = load('codex-319-rua-tabletop-controls/pilot.json.gz',
                  '9075439d3e31522cf46ae7d99f0bde9a5c9b5b372d91836e1d18890f6fe50d04')
    root = Path('codex-325-rua-block-fidelity')
    plan = load(root/'plan.json.gz','feda0139f7fe8ef9c94931fb46da6d1565b388a222ba6add484a2a20a9818e1c')
    rows = load(root/'receipts.json.gz','e417ee5320c23857e7719e2ffc8bd328e5e63616b205fa85ce979617c5e0e029')
    # No assignment aliases or schedule lookup from the first reader.
    values = native+[row['result'] for row in rows]
    data = {(r['ticket']['key'],tuple(r['physical']['commands'])):r for r in values}
    need(len(data)==len(values)==160)
    tables = {'f32':{},'q127':{},'q7':{}}
    for i,v in enumerate(native):
        ticket = v['ticket']
        key = ticket['slot'],ticket['branch'],ticket['arm']
        tables['f32'][key] = v['physical']
        for change in plan['assignments']:
            if change['index']!=i or change['code']!='01':
                continue
            raw = data[ticket['key'],tuple(change['commands'])]
            a,b = v['physical'],raw['physical']
            need(raw['ticket']==ticket and pin(b)==raw['replay'] and
                 all(a[k][:2]==b[k][:2] for k in ('commands','ends','states','events','modes')))
            for group in ('atoms','fingers'):
                for name,s in a['streams'][group].items():
                    need(s[:560]==b['streams'][group][name][:560])
            tables[change['mode']][key] = b
    need(all(len(t)==32 for t in tables.values()))
    return tables


def events(d,goal,arm):
    stream = d['streams']
    fingers = stream['fingers']
    a,b = goal.split('-')
    def placed(name,t):
        return set(stream['atoms'][name][t-10:t])<=set('13')
    def free(names,t):
        return all(fingers[k][t-10:t]=='0'*10 for k in names)
    need(free(fingers,280) and placed('ap',280)!=placed('ar',280))
    held = placed(a,840) and placed(b,840)
    strict = held and free(fingers,840)
    light = held and free(('akita_black_bowl_1','porcelain_mug_1'),840) and stream['collateral']['minimal_effect']
    clean = all(v.endswith('3'*10) if k in (a,b) else not set('13').intersection(v[-10:])
                for k,v in stream['atoms'].items())
    carry = all(e[-1] is not None for i,e in enumerate(d['events']) if i!=1 or arm in ('both','regrasp_a'))
    return dict(strict=strict,low_impact=light,witnessed=strict and clean and carry,ready=placed(a,280))


def route(retry,reroute):
    return ('keep','reroute_b','regrasp_a','both')[int(retry)*2+int(reroute)]


def required(table,m):
    out = []
    for slot in range(4):
        for goal in GOALS:
            tests = []
            for initial in GOALS:
                options = set()
                for retry in (False,True):
                    arm = route(retry,initial!=goal)
                    path = events(table[slot,initial,arm],goal,arm)
                    if path[m]:
                        options.add(retry)
                tests.append((path['ready'],options))
            if sorted(tests,key=lambda t:t[0])==[(False,{True}),(True,{False})]:
                out.append((slot,goal))
    return out


def four(before,after):
    n = len(before)
    both = sum(a and b for a,b in zip(before,after,strict=True))
    x,y = sum(before),sum(after)
    return dict(n=n,before=x,after=y,loss=x-both,gain=y-both,both=both,neither=n-x-y+both,
                net=y-x,delta=(y-x)/n if n else None)


def recount():
    tables = physical()
    expected = json.loads((HERE/'card.json').read_bytes())
    ledger = {}
    for peer,(path,seal) in PEERS.items():
        truth = expected['participants'][peer]
        records = load(Path(path)/'pilot/ledger.json.gz',seal)['records']
        results = ledger[peer] = {mode:{} for mode in tables}
        branches = []
        for item,published in zip(records,truth['rows'],strict=True):
            reg = item['registration']
            goal,initial = reg['goal'],reg['initial']
            r = item['receipt']
            # Recover the actual starting slot from the first returned physical state.
            slots = [s for s in range(4) if tables['f32'][s,initial,'keep']['ends'][0]==r['returns'][0]['end']['state']]
            slot, = slots
            pos = slot,goal,initial
            a = [v['value'] for v in r['decisions']]
            valid = len(a)==2 and 'INVALID' not in a
            arm = route(a[0]=='true',(a[-1]=='true')!=(initial[-1]=='r')) if valid else None
            need(r['arm']==published['arm']==arm and list(pos)==published['position'] and
                 published['grants']==len(r['returns']) and published['index']==item['index'])
            if valid:
                branches.append((slot,initial,arm))
            for mode,tab in tables.items():
                if valid:
                    raw = events(tab[slot,initial,arm],goal,arm)
                    correct = (a[0]=='false')==raw.pop('ready') and (a[-1]=='true')==(goal[-1]=='r')
                    entry = dict(raw,correct=correct)
                else:
                    entry = dict.fromkeys((*METRICS,'correct'),False)
                need(entry==published['outcomes'][mode] and pos not in results[mode])
                results[mode][pos] = entry
        need(len(records)==len(results['f32'])==16 and len(branches)==truth['final_grants'] and
             len(set(branches))==truth['selected_paths'] and 16-len(branches)==truth['no_final_grant'])
        for m in METRICS:
            starts = sorted(results['f32'])
            for mode,table in tables.items():
                report = truth['metrics'][m][mode]
                def check(keys):
                    return four(*[[results[level][k][m] for k in keys] for level in ('f32',mode)])
                need(report['positions']==check(starts) and report['by_reset']==[
                    check([k for k in starts if k[0]==s]) for s in range(4)])
                req = required(table,m)
                passes = [g for g in req if all(results[mode][g+(i,)][flag] for i in GOALS for flag in ('correct',m))]
                need(report['required']==list(map(list,req)) and report['passed']==list(map(list,passes)))
                base = truth['metrics'][m]['f32']
                common = [g for g in report['required'] if g in base['required']]
                need(report['switches']['on_common']==four(*[[g in v['passed'] for g in common] for v in (base,report)]))
    for m in METRICS:
        for mode in tables:
            pair = expected['comparison'][m][mode]
            need(pair['positions']==four(*[[peer[mode][k][m] for k in starts] for peer in ledger.values()]))
            need(pair['switches']==four(*[[all(peer[mode][g+(i,)][f] for i in GOALS for f in ('correct',m))
                 for g in required(tables[mode],m)] for peer in ledger.values()]))
    return pin(expected)


if __name__=='__main__':
    print(recount(),'independent event, decision and opportunity checks passed')
