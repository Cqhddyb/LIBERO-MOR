"""Recheck the terminal evidence and build two declaration cards without re-running a policy."""
from __future__ import annotations

import argparse
from dataclasses import asdict
import gzip
import json
from pathlib import Path

import run178 as runner
from freeze178 import HERE, PLAN, SOURCE, encode, evidence, label, locked, need, parent, sha, skill, write
import vla_diag_rua_equivalent_update as metric

PILOT = '138c1a439ffda3123193be21c70514db8b745ed22bca1a5058fd89d5d7bfc4c2'
REST = '01ae8f75d0f94c43559f7a6866e18210add3544769678863ef1bc6c8dece9780'


def sessions(plan,catalog):
    pilot = skill.read(HERE/'pilot.json')
    raw = gzip.decompress((HERE/'rest.json.gz').read_bytes())
    rest = json.loads(raw)
    need(raw==encode(rest)+b'\n' and runner.check(plan,catalog,'pilot',pilot)==PILOT and
         runner.check(plan,catalog,'rest',rest)==REST,'unregistered response session')
    records = evidence()['records']
    known = {k:records[i]['queries'][3] for k,i in plan['known'].items()}
    new = {r['key']:r for session in (pilot,rest) for r in session['rows']}
    calls = known | {k:v['call'] for k,v in new.items()}
    need(list(new)==plan['todo'] and known.keys().isdisjoint(new) and calls.keys()==catalog.keys(),
         'missing or duplicate observer response')
    # The same token sequence and decoded text cannot produce two parsed answers.
    codes = {}
    for call in calls.values():
        r = call['reply']
        need(codes.setdefault(r['response'],(r['choice'],r['tokens']))==(r['choice'],r['tokens']),
             'contradictory response digest')
    return calls,new


def question_set(i,plan,catalog,calls):
    record = evidence()['records'][i]
    row = record['row']
    slots = plan['slots'][4*i:4*i+4]
    same = set()
    for s in slots:
        c = catalog[s['key']]
        m = c['meta']
        same.add(encode([c['rgb'],m['stage'],m['history'],m['opening'],s['goal'][0]]))
        need(s['index']==i and s['truth'] is label(row,s['goal']) and
             s['actual_goal'] is (row['goal']==s['goal']),'changed label')
    need(len(same)==1 and sum(s['online'] for s in slots)==1,'changed frame, history or aperture')
    # The ordered four visible hashes also commit to the fixed package and question template.
    context = sha(encode([s['key'] for s in slots]))
    original = next(s for s in slots if s['online'])
    goal = row['goal']
    other = goal[0]+('p' if goal[1]=='r' else 'r')
    c = metric.Endpoint(row['key'],context,goal[1],other[1],parent.strict(record),label(row,other),
                        row['switch'],original['key'],parent.words(record)[3])
    answers = [metric.Answer(c.request,context,s['goal'][1],s['switch'],s['key'],
                            calls[s['key']]['reply']['choice']) for s in slots]
    return c,answers


def costs(rows):
    return dict(new_calls=len(rows),wait_ns=sum(x['wait_ns'] for x in rows),
                worker_ns=sum(round(x['call']['reply']['ms']*1e6) for x in rows),
                input_tokens=sum(x['call']['input_tokens'] for x in rows),
                output_tokens=sum(x['call']['reply']['tokens'] for x in rows))


def tables(panels):
    return dict(endpoints=[asdict(c) for c,_ in panels],answers=[asdict(a) for _,rows in panels for a in rows])


def split(ids,panels,new):
    records = evidence()['records']
    def take(indices):
        return metric.evaluate(tables([panels[i] for i in indices]))
    def paired(predicate):
        out = {}
        for name,flag in predicate.items():
            group = [i for i in ids if flag(i)]
            if not group:
                out[name] = None
                continue
            score = take(group)
            a = score['actual']
            out[name] = dict(requests=len(group),original=score['original']['done_if_positive'],
                             keep=a['keep']['done_if_positive'],switch=a['switch']['done_if_positive'],
                             positive=a['by_truth']['positive'],negative=a['by_truth']['negative'])
        return out
    all_rows = take(ids)
    selected = list(dict.fromkeys(a.key for i in ids for a in panels[i][1] if a.key in new))
    need(all_rows['other_unique_inputs']==len(selected),'wrong new query denominator')
    eligible = {j for i in ids[::2] if parent.reason(records[i],records[i+1])=='eligible' for j in (i,i+1)}
    return dict(starts=len({(PLAN[i].room,PLAN[i].init) for i in ids}),all=all_rows,
                usage=costs([new[k] for k in selected]),
                by_original=paired({'keep':lambda i:not PLAN[i].switch,'switch':lambda i:PLAN[i].switch}),
                by_room=paired({r:lambda i,r=r:PLAN[i].room==r for r in skill.ROOMS}),
                by_actuation=paired({'normal':lambda i:not PLAN[i].fault,'blocked':lambda i:PLAN[i].fault}),
                by_feedback_eligibility=paired({'eligible':lambda i:i in eligible,'other':lambda i:i not in eligible}),
                by_actual_receiver=paired({'plate':lambda i:PLAN[i].goal[1]=='p','tray':lambda i:PLAN[i].goal[1]=='r'}))


def recount(create=False,folder=None):
    plan,catalog,pin = locked()
    calls,new = sessions(plan,catalog)
    panels = [question_set(i,plan,catalog,calls) for i in range(len(PLAN))]
    card = dict(schema='tray-terminal-equivalence-card-178-v1',source=SOURCE,frozen=pin,pilot=PILOT,rest=REST,
                unique_inputs=len(calls),reused=len(plan['known']),new_physical_trials=0,usage=costs(list(new.values())))
    online = parent.checked()
    groups = dict(development=range(16),transfer=range(16,80))
    for name,ids in groups.items():
        panel = split(ids,panels,new)
        need(panel['all']['original']==online[name]['all']['reporting'] and
             panel['starts']==online[name]['starts'],'changed online reference')
        card[name] = panel
    need(all(card['usage'][k]==sum(card[n]['usage'][k] for n in groups) for k in card['usage']),
         'overlapping sessions across splits')
    if create:
        write(HERE/'card.json',card)
    need(encode(card)==encode(skill.read(HERE/'card.json')),'changed report')
    if folder is not None:
        folder.mkdir()
        for name,ids in groups.items():
            write(folder/(name+'.json'),tables([panels[i] for i in ids]))
    return card


def display(card):
    def fmt(x):
        return f"{x['n']}/{x['d']}" if x['d'] else 'NA'
    print('178 | same endpoint, 80 original declarations + 240 new questions; no new motion')
    for name in ('development','transfer'):
        g = card[name]['all']
        print(name,'| DONE when physically successful (keep, switch)',
              *[fmt(g['actual'][k]['done_if_positive']) for k in ('keep','switch')],
              '| both right on goal flips (keep, switch)',
              *[fmt(g['actual_to_alternative'][k]['flipped']['both_correct']) for k in ('keep','switch')])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write',action='store_true')
    parser.add_argument('--export',type=Path,help='new directory for the generic declaration scorer')
    args = parser.parse_args()
    display(recount(args.write,args.export))
