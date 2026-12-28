"""Physical routing sensitivity on recorded branches; never synthesize a changed trajectory."""
from __future__ import annotations

import argparse
from dataclasses import asdict
from functools import lru_cache
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
for name in ('codex-227-rua-reply-routing','codex-135-rua-physical-action-tree','codex-179-rua-tray-recoverability'):
    sys.path.insert(0,str(HERE.parent/name))
import route227 as routing
from route227 import original, digest, require, write
import card135 as living
import card179 as tray
from vla_diag_rua_crossed import score
from vla_diag_rua_rescue import Choice, Pair

SOURCE = dict(development=routing.PILOT,transfer='20641bc9e01e25468b4b70a8c07f6960f72083f9030a70ee135d9a04defceaf8')
ACTIONS = {'RETRY':'direct','RETRACT':'delegate'}
PLAN = '04aa3b54758e8e48bb482e6892eae22ffbc18a8b74c8ef5161791f055bf52880'
PILOT = 'd9b1980a21e7859fecdaa8eb1cf899ac65e223bb33b21e55189fd28932153cf4'


def read(f):
    return json.loads(f.read_bytes())


def schedule():
    frozen = routing.frozen()
    panels = {}
    for name,parent in frozen['panels'].items():
        panels[name] = {}
        for split,group in parent['splits'].items():
            jobs = group['trials']
            ids = [digest([x['id'],y['id']]) for x,y in zip(jobs[::2],jobs[1::2],strict=True)]
            require(len(set(ids))==len(ids),'duplicate request pair')
            panels[name][split] = ids
    return dict(schema='crossed-physical-228-v1',routing=routing.ROSTER,replies=SOURCE,
                parents={name:dict(roster=digest(read(m.HERE/'freeze.json')),ledger=read(m.HERE/'card.json')['ledger'])
                         for name,m in [('living',living),('tray',tray)]},panels=panels)


def frozen():
    doc = read(HERE/'plan.json')
    require(digest(doc)==PLAN==digest(schedule()),'changed registration')
    return doc


@lru_cache(None)
def tree():
    report,leaves = living.checked()
    jobs = living.f.checked()['jobs']
    require(report['ledger']==frozen()['parents']['living']['ledger'],'different living tree')
    result = {living.ancestors(job)[-1]:leaf for job,leaf in zip(jobs,leaves,strict=True)}
    require(len(result)==80,'incomplete physical tree')
    return result


@lru_cache(None)
def tray_data():
    report = tray.recount()
    spec,_ = tray.frozen.checked()
    raw = gzip.decompress((tray.HERE/'branches.json.gz').read_bytes())
    require(tray.sha(raw)==report['ledger']==frozen()['parents']['tray']['ledger'],'different tray ledger')
    cases = {v['request']:v for v in spec['cases']}
    require(len(cases)==80,'incomplete tray menu')
    return cases,tray.judgments(spec,json.loads(raw))


def arm(name,item):
    row = item['row']
    word = item['queries'][2]['reply']['choice']
    require(word in ACTIONS,'unavailable response')
    if name=='living':
        selected_route = living.f.route(living.f.live.words(row))
        leaves = {w:tree()[row['init'],selected_route,row['fault'],w] for w in ACTIONS}
        views = [dict(rgb=d['rgb'],opening=d['opening']) for d in row['online']['decisions'][:3]]
        require(all(v['views'][:3]==views for v in leaves.values()) and
                len({v['physical']['requested_prefix'] for v in leaves.values()})==1,'different living hand-back')
        options = {w:living.physical(v,row['goal']) for w,v in leaves.items()}
    else:
        cases,lookup = tray_data()
        case = cases[row['key']]
        require((case['goal'],case['room'],case['init'],case['fault'],case['selected'])==
                (row['goal'],item['room'],row['init'],row['fault'],word),'different tray hand-back')
        options = {w:lookup[case['actions'][w]] for w in ACTIONS}
    fact = row['physical']
    require(digest(options[word])==digest(fact)==row['replay'],'changed original physical judgment')
    for result in options.values():
        require(all(result[k]==fact[k] for k in ('prefixes','changed','held','target_mask')) and
                result['grip_blocks'][:12]==fact['grip_blocks'][:12] and
                result['process']['terminal']['horizon']==280,'action applied on another robot or at another tick')
    choice = Choice(tray.extract(options['RETRY']),tray.extract(options['RETRACT']),ACTIONS[word],tray.extract(fact))
    if name=='tray':
        require(choice==tray.choice(case,lookup),'tray branch mismatch')
    return choice,dict(episode=row['key'],goal=row['goal'],branch={w:digest(v) for w,v in options.items()})


def measure(name,split,plan,expected,out):
    docs = [v for v in original.parent(name) if (v['row']['init']==0)==(split=='development')]
    ids = plan['panels'][name][split]
    rows,links = [],[]
    for key,x,y in zip(ids,docs[::2],docs[1::2],strict=True):
        a,b = x['row'],y['row']
        require(key==digest([a['key'],b['key']]) and (a['fault'],b['fault'])==(False,True) and
                all(a[k]==b[k] for k in ('init','goal','switch')),'pairing changed')
        eligible = (routing.release_forks.reason(a,b) if name=='living' else original.card176.reason(x,y))=='eligible'
        normal,first = arm(name,x)
        interrupted,second = arm(name,y)
        links.append([first,second])
        rows.append(asdict(Pair(key,eligible,normal,interrupted)))
    portable = dict(registered=ids,pairs=rows)
    result = score(portable)
    main = result['scheduled']
    require(main['changed_pairs']==expected['checks']['release']['changed_pairs'] and
            result['opportunities']['pairs']==expected['release']['eligible'] and
            main['all']['strict']['bound']==expected['report']['bound']['strict'],'source choice or success drift')
    if out is not None:
        write(out/(name+'.json'),portable)
    return dict(evidence=digest(links),projection=digest(portable),result=result,
                direct_ticks={s:20*main['all']['direct'][s] for s in ('bound','crossed')},
                tail_ticks=40*len(docs))


def check(split,*,save_result=False,out=None):
    require(split in SOURCE,'missing split')
    if split=='transfer':
        require(PILOT and digest(check('development'))==PILOT,'missing pilot')
    plan = frozen()
    reference = routing.check(split)
    require(digest(reference)==SOURCE[split],'wrong callback references')
    if out is not None:
        out.mkdir(parents=True,exist_ok=False)
    doc = dict(plan=PLAN,split=split,new_tails=0,new_policy_calls=0,new_episodes=0,
               panels={n:measure(n,split,plan,ref,out) for n,ref in reference['panels'].items()})
    path = HERE/(split+'.json')
    if save_result:
        write(path,doc)
    require(read(path)==doc and digest(read(path))==digest(doc),'changed crossed release table')
    return doc


def display(doc):
    for name,panel in doc['panels'].items():
        z = panel['result']['scheduled']
        print('228 |',name,'| matched physical branches, not new SR | strict bound / crossed / n',
              *[z['all']['strict'][k] for k in ('bound','crossed','pairs')],
              '| lost',z['all']['strict']['loss'],'| gained',z['all']['strict']['gain'],
              '| direct ticks each',panel['direct_ticks']['bound'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('roster','development','transfer'))
    parser.add_argument('--out',type=Path)
    parser.add_argument('--write',action='store_true')
    args = parser.parse_args()
    if args.mode=='roster':
        require(args.out is None,'use --out on a measured panel')
        if args.write:
            write(HERE/'plan.json',schedule())
        print(digest(schedule()) if args.write else digest(frozen()))
    else:
        doc = check(args.mode,save_result=args.write,out=args.out)
        print(digest(doc))
        display(doc)
