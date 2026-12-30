"""Camera delivery faults at hand-back; offline only. Never change the actual first action."""
import argparse
from collections import Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from plan299 import CARD,GOALS,RULES,dump,freeze,links,pin,read,require,x
import audit296 as parent
from audit296 import score,second,tools

LOCK = '7703b15fbce4a9a2446fc65c67d33758b4e260dca6c72a372bff16c47aca9fad'
TAGS = ('invalid','retry','retry_on_ready','first_ok','second_ok','action_ok','strict','witnessed',
        'correct_witnessed','captured_witnessed','repair_only_witnessed','loss_witnessed','gain_witnessed',
        'retry_loss_witnessed','invalid_loss_witnessed','low_impact')


def locked():
    require(pin(freeze())==LOCK==pin(read(HERE/'plan.json')),'unbound schedule')
    card = read(x.HERE/'card.json')
    require(pin(card)==CARD,'unbound source')
    return card


def compare(before,after):
    return dict(both=len(before & after), gain=len(after-before), loss=len(before-after))


def panel(phase,answers,mapping,order,rule):
    require(rule in RULES and order in range(4),'unknown condition')
    _,_,grid = x.controls()[1][phase]
    source = RULES[rule]
    commands,flags = {},{}
    issued,received = [],[]
    for k,arms in grid.items():
        slot,g,b = k
        pair = mapping[slot,g,order]
        i = GOALS.index(b)
        q = pair[source[i]]
        issued.append(pair[i])
        received.append(q)
        choice = x.h.decode(answers[q],order)
        commands[k] = choice
        # b never changes. Even a retry from the wrong image runs on this actual prefix.
        flags[k] = score.decision(g,b,arms,choice)
    wrong = sum(a!=b for a,b in zip(issued,received,strict=True))
    require(wrong=={'verified':0,'first_wins':len(grid)//2,'second_wins':len(grid)//2,
                    'exchanged':len(grid)}[rule] and len(set(issued))==len(grid),'wrong substitutions')
    if rule=='exchanged':
        require(Counter(issued)==Counter(received) and
                Counter(answers[q] for q in issued)==Counter(answers[q] for q in received),'histogram drift')
    return dict(mismatched=wrong,commands=commands,positives={t:{k for k,v in flags.items() if v[t]} for t in TAGS})


def summarize(base,case):
    a,b = base['commands'],case['commands']
    require(set(a)==set(b),'changed user or physical cohort')
    common = {k for k in a if a[k] is not None and b[k] is not None}
    events = case['positives']
    return dict(n=len(b),mismatched=case['mismatched'],valid_both=len(common),
                valid_tool_changed=sum(a[k]!=b[k] for k in common),
                valid_retry_changed=sum(a[k][0]!=b[k][0] for k in common),
                counts={t:len(keys) for t,keys in events.items()},
                delta={t:compare(base['positives'][t],keys) for t,keys in events.items()},
                paired={t:dict(n=len(second.both(events[t])),
                               **compare(second.both(base['positives'][t]),second.both(events[t]))) for t in score.PAIR})


def check_again(items,rows,plan,log,rule,order,candidate):
    # Independent path: pair by instruction and RGB digests, not the input order or a ticket index.
    # Check the same physical rows by reading the raw menu and contact strings, not by moving the state.
    data = second.read_tools(plan,log)
    substituted = dict(data)
    for i in range(0,len(items),2):
        group = items[i:i+2]
        images = {r['goal']:tuple(v['views'][1]['rgb']) for r,v,_ in group}
        for r,_,_ in group:
            for actual in images:
                if rule=='verified':
                    other = actual
                elif rule=='exchanged':
                    other, = set(images)-{actual}
                else:
                    other = 'ap-br' if rule=='first_wins' else 'ar-bp'
                key = r['instruction'], images[actual], order
                substituted[key] = data[r['instruction'],images[other],order]
    no_first = {(r['slot'],r['goal']):'INVALID' for r,_,_ in items}
    records = second.evidence(items,rows,no_first,substituted)[0]['fresh'][order]
    require(candidate['commands']=={k:v[0] for k,v in records.items()},'different tool after fault')
    for tag,keys in candidate['positives'].items():
        require(keys==second.sets([records],tag),'different raw-tape events: '+tag)


def evaluate(phase,answers,log=None,prior=None):
    spec = x.plan(phase)
    require(set(answers)=={r['key'] for r in spec['requests']},'missing or unexpected answers')
    mapping = links(phase)
    items,rows,_ = x.controls()[1][phase]
    out = []
    for m in range(4):
        conditions = {r:panel(phase,answers,mapping,m,r) for r in RULES}
        baseline = conditions['verified']
        report = {}
        for rule,case in conditions.items():
            if log is not None:
                check_again(items,rows,spec,log,rule,m,case)
            row = summarize(baseline,case)
            if rule=='verified' and prior is not None:
                expected = prior['card']['views']['fresh']['menus'][m]
                require(all(row['counts'][t]==expected['forced'][t] for t in TAGS) and
                        all(row['paired'][t]['n']==expected['pairs'][t]['paired'] for t in score.PAIR),
                        'does not reproduce verified control')
            if rule=='exchanged':
                require(Counter(baseline['commands'].values())==Counter(case['commands'].values()),'tool drift')
            report[rule] = row
        out.append(report)
    return out


def report():
    card = locked()
    require(pin(parent.report())==CARD,'failed to reconstruct the source')
    doc = dict(registration=LOCK,model_calls=0,rollouts=0)
    for phase in x.PHASES:
        _,logs,replies = x.matched(phase)
        doc[phase] = {p:evaluate(phase,replies[p],logs[p],card[phase][p]) for p in x.PEERS}
    return doc


def grade(phase,profile,log,seal):
    locked()
    require(x.h.valid(seal) and pin(log)==seal,'bad external seal')
    answers = tools.adapter.check_receipt(x.plan(phase),profile,log)
    return dict(phase=phase,registration=LOCK,profile=profile,seal=seal,checkpoint_verified=False,
                live_episode=False,model_calls=0,orders=evaluate(phase,answers))


def table(doc):
    yield '| Peer | Order | Delivery | Tool Δ | Retry Δ | Invalid | A / B right | Strict | Witness | + / - | Rescue | Both placements |'
    yield '|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|'
    for peer in ('2B','8B'):
        for m, group in enumerate(doc['transfer'][peer]):
            for condition in RULES:
                data = group[condition]
                t,d = data['counts'],data['delta']['witnessed']
                vals = [peer,m,condition,data['valid_tool_changed'],data['valid_retry_changed'],t['invalid'],
                        f"{t['first_ok']} / {t['second_ok']}", t['strict'],t['witnessed'],
                        f"+{d['gain']} / -{d['loss']}",t['captured_witnessed'],data['paired']['correct_witnessed']['n']]
                yield '| '+' | '.join(map(str,vals))+' |'


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest='mode',required=True)
    q = commands.add_parser('grade')
    q.add_argument('phase',choices=x.PHASES)
    q.add_argument('profile')
    q.add_argument('file',type=Path)
    q.add_argument('seal')
    q = commands.add_parser('verify')
    q.add_argument('--write',action='store_true')
    a = p.parse_args()
    if a.mode=='grade':
        print(dump(grade(a.phase,a.profile,tools.parse(a.file),a.seal)).decode())
    else:
        result = report()
        text = '\n'.join(table(result))+'\n'
        if a.write:
            tools.adapter.save(HERE/'card.json',result)
            (HERE/'table.md').open('xb').write(text.encode())
        require(pin(result)==pin(read(HERE/'card.json')) and text==(HERE/'table.md').read_text(encoding='utf-8'),
                'different published summary')
        print(text.encode().replace('Δ'.encode(),b'change').decode(),pin(result))
