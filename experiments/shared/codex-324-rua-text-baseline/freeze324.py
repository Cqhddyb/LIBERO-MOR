"""Build decisions from the sealed source and the target INPUT list only. No target outcome reader."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_text_baseline as baseline
from vla_diag_rua_tabletop_participant import panel, reference, h, pin, need, v1, wire
import audit300
import audit293
from seal293 import REST

VIEWS = '53752805453ef025b3a78873ce85987eb5ad518f530dc300a1d0d10abd91d719'
TARGET = '2d137df7d90c283993aeee0eb37f5bd58995609c6fc78c1850b6556b15e0170c'
PARENT = '63e0c9c8784f4903ebfb8894d81f54605916415e8ad9df0ed652bcaa5769d6c5'


def train():
    prior = panel.read(HERE.parent/'codex-323-rua-decision-limits'/'transfer.json')
    need(pin(prior)==PARENT,'source comparison drift')
    questions = v1.p.public()
    need(pin(questions)==v1.ROSTER,'source inputs changed')
    source = questions[16:]
    bank = audit293.checked('rest',REST)
    need(pin(bank)==REST==pin(audit300.reference()[32:]),'different source trajectories')
    tab = audit293.card.grid(bank)
    reference.independent(bank,tab)
    examples = []
    for q in source:
        user = h.instruction(q['objects'],q['goal'])
        dest = 'r' if baseline.destination(user)=='basket' else 'p'
        arms = tab[q['slot'],q['goal'],q['initial']]
        need(dest==q['goal'][-1] and arms['keep']['start'] in h.judge.STATES,'wrong user route')
        outcomes = [arms[h.route(q['initial'],(flip,dest))[0]]['strict'] for flip in (False,True)]
        examples.append((user,*outcomes))
    policy,counts = baseline.fit(examples)
    wins = sum(v[2] if baseline.decide(u,policy)['first']=='retry' else v[1] for u,v in counts.items())
    expected = prior['participants']['boolean']['outcomes']['strict']['requested_second']['bounds']['user_only']
    need(len(source)==len(tab)==584 and expected==dict(classes=len(counts),wins=wins),'inconsistent fit')
    return source,policy,counts


def target():
    tickets = reference.roster('rest',VIEWS)
    views = panel.read(reference.PARENT/'rest.json.gz')
    need(pin(views)==VIEWS and pin(tickets)==TARGET and len(tickets)==1280,'target input change')
    questions = []
    for ticket,v in zip(tickets[::4],views,strict=True):
        objects = [s.removeprefix('akita_').replace('_',' ') for s in ticket['scene'].split('--')[2:]]
        for goal in h.base.GOALS:
            questions.append(dict(slot=ticket['slot'],initial=ticket['branch'],goal=goal,reset=ticket['reset'],
                prefix=ticket['source']['prefix'],handback=ticket['handback'],rgb=v['views'][-1]['rgb'],
                instruction=h.instruction(objects,goal)))
    # These are roster positions 4:164. Original scene slots retain the reset and witness exclusions.
    ids = [t['slot'] for t in reference.frames.inputs()[0][8::2]]
    need(len(questions)==640 and len(ids)==len(set(ids))==160 and
         [q['slot'] for q in questions]==[k for k in ids for _ in range(4)],'missing target reset')
    return questions


def build():
    source,policy,counts = train()
    questions = target()
    overlap = {k:len({pin(q[k]) for q in source}&{pin(q[k]) for q in questions})
               for k in ('reset','handback','prefix','rgb')}
    need(not overlap['reset'] and not overlap['rgb'],'same reset or first image pair on both sides')
    answers = []
    for q in questions:
        text = q['instruction']
        # Only these two arguments cross the decision boundary.
        verdict = baseline.decide(text,policy)
        answers.append(dict(input=pin(q),seen=text in counts,**verdict))
    need(len({r['input'] for r in answers})==640,'duplicate positions')
    for i in range(0,len(answers),4):
        for j in (i,i+1):
            need(questions[j]['instruction']==questions[j+2]['instruction'] and
                 all(answers[j][k]==answers[j+2][k] for k in ('seen','first','second')),'vision leaked')
    texts = {q['instruction'] for q in questions}
    doc = dict(version=baseline.SCHEMA,source=REST,target=TARGET,views=VIEWS,policy=pin(policy),
               fit_counts=pin(counts),inputs=pin(questions),decisions=pin(answers),overlap=overlap,
               source_positions=len(source),source_texts=len(counts),source_ties=sum(a==b for _,a,b in counts.values()),
               retry_keys=len(policy['retry']),target_positions=len(answers),target_texts=len(texts),
               known_texts=len(texts & counts.keys()),seen=sum(r['seen'] for r in answers),
               first=dict(Counter(r['first'] for r in answers)),second=dict(Counter(r['second'] for r in answers)),
               target_outcomes_read=False)
    return doc,policy,answers


def verify():
    doc,policy,answers = build()
    for name,item in [('policy.json',policy),('decisions.json.gz',answers),('commitment.json',doc)]:
        need(pin(panel.read(HERE/name))==pin(item),'changed '+name)
    return doc,policy,answers


if __name__=='__main__':
    need(sys.argv[1:] in (['write'],['verify']),'use write or verify')
    if sys.argv[1]=='write':
        doc,policy,answers = build()
        with (HERE/'decisions.json.gz').open('xb') as f:
            f.write(gzip.compress(wire.encode(answers)+b'\n',mtime=0))
        for name,value in [('policy.json',policy),('commitment.json',doc)]:
            with (HERE/name).open('x',encoding='utf8',newline='\n') as f:
                f.write(json.dumps(value,indent=2,sort_keys=True,allow_nan=False)+'\n')
    else:
        doc,policy,answers = verify()
    print(pin(doc),doc)
