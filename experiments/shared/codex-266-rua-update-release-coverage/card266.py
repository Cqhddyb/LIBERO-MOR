"""Recombine registered user requests, not selected skill labels, into four-cell families."""
import argparse
from collections import defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent/'codex-263-rua-judge-conformance'), str(HERE.parents[2]/'scripts')]
import card263 as parent
import vla_diag_rua_joint_coverage as joint
from vla_diag_rua_endpoint_check import encode, judge, load, pin, require

ROSTER = 'afcda4e99a82955feccd85bd7ed7e5e2ecd7b45948a9f92691a488fa3a8a6981'
FROZEN = {'living':'4f10c710200df4fb5e2000d544ae6a5573439ea25a1667163ecca3644537c6db',
          'tray':'b027271d26f1e22369a229eebb769c4fba06a68b18369b1978695831f2b16f53'}
MODEL = '0c351dd01ed87e9c1b53cbc748cba10e6187ff3b'


def imported(name, split):
    roster = load(parent.SOURCE/'plan.json')
    require(pin(roster)==ROSTER, 'incorrect source roster')
    part = roster['panels'][name][split]
    require(pin(part['plan'])==part['pin'] and part['plan']['horizon']==280,'wrong split')
    archive = gzip.decompress((HERE.parent/parent.SOURCES[name]/'episodes.json.gz').read_bytes())
    require(sha256(archive).hexdigest()==roster['sources'][name],'source ledger mismatch')
    bank = json.loads(archive)
    require(bank['frozen']==FROZEN[name] and encode(bank)+b'\n'==archive,'wrong upstream panel')
    items = [item for item in bank['records'] if (item['row']['init']==0)==(split=='development')]
    n = (8 if name=='living' else 16)*(1 if split=='development' else 4)
    require(len(items)==n,'wrong split size')
    starts, observations, raw, groups = {}, {}, {}, defaultdict(dict)
    policy = pin([MODEL, 'greedy_sdpa', 'bfloat16', bank['protocol'], bank['frozen']])
    for t, item in zip(part['plan']['trials'],items,strict=True):
        check = bank['gates'][item['gate']]
        require((check['pin'],check['decoder'],check['dtype'])==(MODEL,'greedy_sdpa','bfloat16'),'policy drift')
        row = item['row']
        room, layout = t['surface'],row['init']
        require(type(layout) is int and 0<=layout<=4 and room in ('living','kitchen','study'),'unknown start')
        key, initial = t['id'], t['initial']
        require(key==row['key'] and key not in raw and t['final']==row['goal'],'wrong request')
        site = pin([bank['frozen'],room,layout])
        op = row['online']['decisions'][0]
        start_views = pin([op['rgb'],op['opening']])
        require(observations.setdefault(site,start_views)==start_views,'inconsistent start evidence')
        starts[site] = (room,layout)
        slot = 2*int(initial!=t['final']) + int(t['interrupted'])
        family = groups[site,initial]
        require(slot not in family,'duplicate family position')
        family[slot] = key
        raw[key] = (t,item)
    plan = dict(version=joint.VERSION,policy=policy,horizon=280,starts=[])
    for site,(_,layout) in starts.items():
        requests = []
        for obj in range(2):
            initial = 'ab'[obj]+'pr'[(layout+obj)%2]
            ids = groups[site,initial]
            require(set(ids)==set(range(4)), 'incomplete four-cell request')
            requests.append(dict(initial=initial,ids=[ids[i] for i in range(4)]))
        plan['starts'].append(dict(start=site,requests=requests))
    trials = joint.roster(plan)
    require(set(trials)==set(raw) and len(starts)*8==n, 'source omissions')
    rows = []
    for key, trial in trials.items():
        t, item = raw[key]
        require(all(trial[k]==t[k] for k in ('initial','final','interrupted')),'different intervention')
        case,truth = parent.project(name,t,item)
        checked = judge(case)
        require(tuple(checked[k] for k in parent.FIELDS)==truth,'endpoint drift')
        row = item['row']
        motion, decisions, queries = row['physical'],row['online']['decisions'],item['queries']
        require(len(decisions)==4 and all(q['reused'] is False for q in decisions),'reused decision')
        def decision(i):
            response = queries[i]['reply']
            return [decisions[i]['rgb'],decisions[i]['opening'],response['query'],response['choice']]
        first = pin([motion['prefixes']['140'],decision(0),decisions[1]['rgb'],decisions[1]['opening']])
        second = pin([first,motion['prefixes']['220'],decision(1)])
        rows.append(dict(trial=trial,plan=pin(plan),policy=policy,ticks=case['ticks'],replay=row['replay'],
                         prefix140=first,prefix220=second,end=case['end'],selected=case['selected'],
                         changed=motion['changed'],held=bool(motion['held']),mask=motion['target_mask'],
                         recovery=queries[2]['reply']['choice'],declaration=queries[3]['reply']['choice']))
    return plan,rows


def evaluate(split, export=None):
    panels = {}
    for name in FROZEN:
        plan,rows = imported(name,split)
        panels[name] = joint.score(plan,pin(plan),rows,pin(rows))
        if export:
            for label,data in [('plan',plan),('records',rows)]:
                with (export/f'{name}-{split}-{label}.json').open('xb') as out:
                    out.write(encode(data)+b'\n')
    return dict(roster=ROSTER,split=split,panels=panels,new_calls=0,new_trials=0)


DEV = 'e2d3e84da6432177349239cfcaf6c9aca967268861da7d1dad760a8b5f871399'


def development(export=None):
    card = evaluate('development',export)
    require(pin(card)==pin(load(HERE/'development.json'))==DEV,'different development result')
    return card


TRANSFER = 'a45387b8dabb078963e275d6c22ebd391a5dc300cd323b1d80727cc394fde0e0'


def verified(export=None):
    if export is not None:
        export.mkdir()
    dev = development(export)
    report = evaluate('transfer',export)
    require(pin(report)==pin(load(HERE/'transfer.json'))==TRANSFER, 'different transfer result')
    return dev,report


def display(report):
    for name,card in report['panels'].items():
        p = card['profiles']['strict']
        f = card['feedback']
        print('266 |', report['split'], name,'| strict', p['episodes'],'/', card['trials'],
              '| all four',p['all_four'],'/',card['families'],'| both objects', p['both_families'],'/',card['starts'],
              '| all four + DONE',card['agreement']['both'],'| both recoveries',
              f['appropriate_both_destinations'],'/',f['eligible_families'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, help='export the four plan and record pairs to a new directory')
    parser.add_argument('--parents', action='store_true', help='also verify original readers (NumPy and Pillow)')
    args = parser.parse_args()
    if args.parents:
        sys.path.insert(0,str(parent.SOURCE))
        import ledger225
        for part in ('development','transfer'):
            ledger225.check(part)
    for report in verified(args.out):
        display(report)
        if args.out:
            for label,entry in report['panels'].items():
                print(label,report['split'],'plan',entry['plan'],'ledger',entry['ledger'])
