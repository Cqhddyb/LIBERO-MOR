"""Independent arithmetic on compact event strings and flattened writer/command tapes.

No dependency on the Open Control, Atlas, or contact readers. Authentication and
plan reconstruction remain the responsibility of the original archive readers.
"""
from collections import Counter
from itertools import combinations
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
from vla_diag_atlas_outcomes import read, pin, encode, require

FILES = {'338':('338-rua-crossed-handback','physical'), '339':('339-rua-visual-handover','physical'),
         'hold':('339-rua-visual-handover','hold'), '341':('341-rua-physical-pipes','physical')}
ARMS = ('direct','fixed','hybrid','takeover')


def same(x,y):
    require(encode(x)==encode(y), 'independent RUA contact count differs')


def position(tape):
    hits = sorted(tape)
    return dict(ticks=len(tape),first=hits[0] if hits else None,last=hits[-1] if hits else None)


def streak(samples):
    return min(samples & {i+1 for i in samples} & {i+2 for i in samples}, default=None)


def inspect(row, tag):
    ev = row['events']
    p = row['online']['physical']['process']
    target, = p['stable_grips']
    receiver = 'basket_1' if tag.endswith('r') else 'plate_1'
    aux = set(ev['contact'])-{target,receiver}
    steps = set(range(1,281))
    tail = set(range(271,281))
    robot = {k:{i for i,v in enumerate(text,1) if int(v)&4} for k,text in ev['contact'].items()}
    fingers = {k:{i for i,v in enumerate(text,1) if int(v)&3} for k,text in ev['contact'].items()}
    dual = {i for i,c in enumerate(ev['contact'][target],1) if c=='7'}
    incidental = set.union(*(robot[k] for k in aux))
    other = set.union(*(fingers[k] for k in aux))
    roles = {'white_yellow_mug_1':'spare_mug','plate_1':'other_receiver','basket_1':'other_receiver'}
    parts = {}
    for k in aux:
        obs = p['collateral']['by_body'][k]
        parts[roles.get(k,'other_target')] = [len(robot[k]),obs['max_mm'],obs['max_deg']]
    require(len(parts)==3,'three distinct bystanders')
    end = {k:len(f&tail) for k,f in fingers.items() if f&tail}
    goal = ev['goal'].endswith('1'*10)
    released = goal and target not in end
    effect = [len(incidental),max(v[1] for v in parts.values()),max(v[2] for v in parts.values())]
    clean = len(incidental)<=2 and max(effect[1:])<=10+1e-9
    non_target = set(end)-{target}
    kind = 'none' if not non_target else 'receiver' if non_target=={receiver} else (
           'both' if receiver in end else 'bystander')
    judge = dict(cost=effect,parts=parts,terminal_finger_ticks=end,released=released,strict=goal and not end,
                 relaxed=goal and set(end)<={receiver},tolerant=released and clean,end=kind,
                 run3=streak(other) is not None,finger_ticks=len(other))
    writers, tape = {}, {}
    for call in row['wire']['rows']:
        i = call['tick']
        for j, command in enumerate(call['applied'],1):
            writers[i+j] = call['writer']
            tape[i+j] = command
    require(set(writers)==steps, 'missing command')
    streams = dict(target=robot[target],target_bilateral=dual,receiver=robot[receiver],
                   bystander=incidental,bystander_fingers=other)
    n3 = sorted(incidental)[2] if len(incidental)>=3 else None
    usage = {}
    for writer in ('direct','skill'):
        own = {i for i in steps if writers[i]==writer}
        usage[writer] = dict(ticks=len(own),**{k:len(own & v) for k,v in streams.items()})
    arm = dict(judge=judge,spans={k:position(v) for k,v in streams.items()},by_writer=usage,
               bystander_third=n3,third_writer=writers.get(n3),bystander_finger_run3=streak(other))
    return arm, dict(action=tape,writer=writers,robot=robot[target],dual=dual,aux=incidental,
                     digit=fingers[target],judge=judge)


def pair(a,b):
    def first(k):
        return min((i-1 for i,v in a[k].items() if b[k][i]!=v),default=None)
    split = None
    cut = first('action')
    if cut is not None:
        history = set(range(1,cut+1))
        live = history & a['robot']
        held = history & a['dual']
        require(live==history & b['robot'] and held==history & b['dual'] and history & a['aux']==history & b['aux'],
                'prefix mismatch')
        if not cut:
            label = 'not_sampled'
        elif cut not in live:
            label = 'no_current_contact'
        elif cut not in a['digit']:
            label = 'robot_only'
        elif {cut-2,cut-1,cut} <= held:
            label = 'bilateral_three'
        else:
            label = 'other_finger'
        def after(x):
            return dict(target_ticks=len(x['robot']-history),bystander_ticks=len(x['aux']-history),
                        bilateral_ticks=len(x['dual']-history),first_suffix_bilateral_three=streak(x['dual']-history))
        contact = dict(mode=label,gap_since_robot=cut-max(live) if live else None,
                       previous_bilateral_three=streak(held) is not None)
        used = len(history & a['aux'])
        split = dict(before=contact,prior_bystander_ticks=used,already_over_two=used>=3,left=after(a),right=after(b))
    out = dict(writer=first('writer'),command=cut,split=split)
    for k in ('strict','relaxed','tolerant'):
        x,y = a['judge'][k], b['judge'][k]
        out[k] = ('both_pass' if x else 'both_fail') if x==y else ('gain' if y else 'loss')
    return out


def check(card):
    require(set(card['conditions'])=={'338','339','hold1','hold2','341'} and card['participant_score'] is None,
            'wrong conditions')
    total = 0
    for cohort, (directory, prefix) in FILES.items():
        path = HERE.parent/('codex-'+directory)
        src = read(path/(prefix+'.json.gz'))
        stamp = read(path/('hold-card.json' if cohort=='hold' else 'card.json'))['seal']
        require(pin(src)==stamp==card['sources'][cohort],'archive seal mismatch')
        for i in range(0,len(src['trials']),4):
            chunk = src['trials'][i:i+4]
            rows = [c['trial'] if cohort=='hold' else c for c in chunk]
            group = cohort+rows[0]['id'][-1] if cohort=='hold' else cohort
            tag = rows[0]['id'][:3 if cohort=='341' else 2]
            case = card['conditions'][group]['quartets'][tag]
            same(case['receipts'],pin([{k:r[k] for k in ('start','events','wire','online','replay')} for r in rows]))
            traces = {}
            for r in rows:
                name = r['wire']['arm']
                record,traces[name] = inspect(r,tag)
                same(case['arms'][name],record)
            same(case['contrasts'],{p+'__'+q:pair(traces[p],traces[q]) for p,q in combinations(ARMS,2)})
            total += 4
    for group, section in card['conditions'].items():
        require(len(section['quartets'])==(2 if group=='341' else 4), 'wrong number of requests')
        for key in ('fixed__takeover','hybrid__takeover'):
            pairs = [case['contrasts'][key] for case in section['quartets'].values()]
            cuts = [p['split'] for p in pairs if p['command'] is not None]
            counts = dict(Counter(c['before']['mode'] for c in cuts))
            same(section['summary'][key],dict(n=len(pairs),writer_changes=sum(x['writer'] is not None for x in pairs),
                 command_changes=len(cuts),prior=counts,already_over_two=sum(x['prior_bystander_ticks']>=3 for x in cuts),
                 strict=dict(Counter(x['strict'] for x in pairs))))
    require(total==72, 'wrong evidence pool')


if __name__=='__main__':
    card = read(HERE/'rua-contact.json')
    check(card)
    print('independent check: 72 contact streams and 108 paired boundaries',pin(card))
