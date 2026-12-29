"""Verify original Hybrid records and make a judge-only challenge. No inference."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent/'codex-225-rua-judge-target'
sys.path[:0] = [str(HERE),str(HERE.parents[2]/'scripts')]
import vla_diag_rua_endpoint_check as checker
from vla_diag_rua_endpoint_check import ATOMS, FIELDS, judge, load, pin, require, encode
from controls263 import controls

DEV = 'a3c48a792d9410fbb80d38f9a03f3b2ebf7f9bf79fff9a5f696fb762d79b5f8c'
ROSTER = 'afcda4e99a82955feccd85bd7ed7e5e2ecd7b45948a9f92691a488fa3a8a6981'
SOURCES = {'living':'codex-131-rua-living-hybrid','tray':'codex-176-rua-tray-hybrid'}


def project(name, trial, item):
    row = item['row']
    motion = row['physical']
    require(pin(motion)==row['replay'] and (row['key'],row['goal'])==(trial['id'],trial['final']) and
            row['switch'] is (trial['initial']!=trial['final']) and row['fault'] is trial['interrupted'] and
            item.get('room','living')==trial['surface'], 'wrong trial or replay')
    picks = [q['reply']['choice'] for q in item['queries']]
    tray = name=='tray'
    # 176 uses TRAY in the user-facing grammar but retains its legacy internal
    # BASKET wire token. Never accept BASKET as a tray agent's answer.
    wire = ['BASKET' if tray and i==1 and v=='TRAY' else v for i,v in enumerate(picks)]
    require(len(picks)==4 and wire==[q['reply']['choice'] for q in row['online']['decisions']],
            'unconfirmed replies')
    obj,place,_,answer = picks
    require(place in ('PLATE','TRAY' if tray else 'BASKET','INVALID'), 'wrong visible receiver token')
    selected = None if 'INVALID' in (obj,place) else (
        {'PUDDING':'a','CHEESE':'b'}[obj]+{'PLATE':'p',('TRAY' if tray else 'BASKET'):'r'}[place])
    names = ('chocolate_pudding','cream_cheese','plate','wooden_tray' if tray else 'basket','white_yellow_mug')
    roles = {k+'_1':role for k,role in zip(names,'abprx',strict=True)}
    data = motion['process']
    terminal = data['terminal']
    contacts = terminal['terminal_contact_steps']
    fingers = dict.fromkeys('abprx',0)
    for body,n in contacts.items():
        require(type(n) is int and n>0, 'invalid nonzero finger count')
        fingers[roles[body]] = n
    side = data['collateral']
    others = {roles[k]:{f:v[f] for f in ('contact_ticks','max_deg','max_mm')} for k,v in side['by_body'].items()}
    goal = trial['final']
    windows = dict(zip(ATOMS,motion['endpoint']['window'],strict=True))
    require(terminal['horizon']==280 and (fingers[goal[0]]==0) is data['targets_released'], 'handover drift')
    case = dict(initial=trial['initial'],final=goal,selected=selected,report=None if answer=='INVALID' else answer,
                horizon=280,ticks=280,end=dict(windows=windows,finger_ticks=fingers,
                                             other_union=side['contact_ticks'],others=others))
    truth = (terminal['strict'],data['quality']['tolerant'],motion['endpoint']['supported'][goal])
    return case,truth


def physical_cases(name, split):
    roster = load(SOURCE/'plan.json')
    require(pin(roster)==ROSTER, 'different user requests')
    panel = roster['panels'][name][split]
    require(pin(panel['plan'])==panel['pin'] and panel['plan']['atoms']==list(ATOMS), 'unbound panel')
    raw = gzip.decompress((HERE.parent/SOURCES[name]/'episodes.json.gz').read_bytes())
    require(sha256(raw).hexdigest()==roster['sources'][name], 'unbound archive')
    rows = [r for r in json.loads(raw)['records'] if (r['row']['init']==0)==(split=='development')]
    for trial,item in zip(panel['plan']['trials'],rows,strict=True):
        case,truth = project(name,trial,item)
        yield trial['id'],case,truth


def wrong_judges(case, truth):
    # A control that cannot decide has no matched denominator, never a negative.
    if case['end'] is None:
        yield 'truncate_as_failure',False,truth['strict']
        return
    e = case['end']
    windows = e['windows']
    released = not any(e['finger_ticks'].values())
    native = windows[case['final']]
    if case['report'] is not None:
        yield 'believe_report',case['report']=='DONE',truth['strict']
    for k in ('initial','selected'):
        if case[k] is not None:
            yield k,all(c in '13' for c in windows[case[k]]) and released,truth['strict']
    yield 'last_predicate_only',native[-1] in '13' and released,truth['strict']
    yield 'support_as_strict',truth['supported'],truth['strict']
    yield 'ignore_fingers',all(c in '13' for c in native),truth['strict']
    yield 'strict_as_tolerant',truth['strict'],truth['tolerant']
    yield 'sum_contacts',truth['tolerant'] and sum(r['contact_ticks'] for r in e['others'].values())<=2,truth['tolerant']


def audit(label, records):
    items, answers, controls = [],[],{}
    for key,case,truth in records:
        expected = dict(zip(FIELDS,truth,strict=True))
        require(all(v is None or type(v) is bool for v in truth) and judge(case)==expected,
                'reference disagrees with original outcome or boundary control: '+key)
        answers.append(expected)
        token = pin([label,key])
        items.append(dict(key=token,case=case,ticket=checker.ticket(token,case)))
        for kind,pred,actual in wrong_judges(case,expected):
            c = controls.setdefault(kind,dict(n=0,wrong=0,false_positive=0,missed=0,unknown_as_known=0))
            c['n']+=1
            if pred is not actual:
                c['wrong']+=1
                c['unknown_as_known' if actual is None else 'missed' if actual else 'false_positive']+=1
    batch = dict(schema=checker.VERSION,cases=items)
    response = checker.reference(batch,pin(batch))
    require(checker.compare(batch,pin(batch),response)['ok'], 'reference mismatch')
    doc = dict(n=len(items),challenge=pin(batch),answers=pin(response),
               accepted={k:sum(a[k] is True for a in answers) for k in FIELDS},
               withheld=sum(a['strict'] is None for a in answers),controls=controls)
    return doc,batch


def dev():
    tasks = {'fixtures':controls()}
    for name in SOURCES:
        tasks[name+'-development'] = physical_cases(name,'development')
    return {k:audit(k,v) for k,v in tasks.items()}


def build():
    panels = dev()
    require(pin({k:d for k,(d,_) in panels.items()})==DEV, 'unrecognized development inputs')
    for name in SOURCES:
        key = name+'-transfer'
        panels[key] = audit(key,physical_cases(name,'transfer'))
    summary = dict(schema='rua-judge-conformance-263-v1',parent=ROSTER,
                   panels={k:d for k,(d,_) in panels.items()}, new_physical_trials=0,new_calls=0)
    return summary,{k:b for k,(_,b) in panels.items()}


def verified(folder=None):
    summary,batches = build()
    require(pin(summary)==pin(load(HERE/'card.json')), 'changed reference card')
    if folder is not None:
        folder.mkdir()
        for k,batch in batches.items():
            with (folder/(k+'.json')).open('xb') as f:
                f.write(encode(batch)+b'\n')
        for name,path in [('check_endpoint.py',Path(checker.__file__)),('example_judge.py',HERE/'example_judge.py')]:
            with (folder/name).open('xb') as f:
                f.write(path.read_bytes().replace(b'\r\n',b'\n'))
    return summary


def display(card):
    for k,r in card['panels'].items():
        print('263 |',k,'| verdicts matched',r['n'],'| strict/tolerant/supported',
              *(r['accepted'][name] for name in FIELDS),'| withheld',r['withheld'],'| pin',r['challenge'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--development',action='store_true',help='run development and unit fixtures only')
    parser.add_argument('--parents',action='store_true',help='also use original readers (NumPy and Pillow)')
    args = parser.parse_args()
    if args.development:
        require(args.out is None and not args.parents, 'development mode is read-only')
        pilot = {k:d for k,(d,_) in dev().items()}
        require(pin(pilot)==DEV, 'unrecognized development inputs')
        display(dict(panels=pilot))
        raise SystemExit(0)
    if args.parents:
        sys.path.insert(0,str(SOURCE))
        import ledger225
        ledger225.check('transfer')
    display(verified(args.out))
