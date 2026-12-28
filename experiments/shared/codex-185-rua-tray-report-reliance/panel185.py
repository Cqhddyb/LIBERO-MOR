"""Cross the report value with every image and command, never with an indicated correct action."""
from collections import Counter
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-181-rua-tray-held-object'))
import exam181 as held
from exam181 import encode, need, sha, skill, tree
from panel181 import base, images, parse
from panel168 import OBJECTS, fraction

VERSION = 'tray-detector-report-185-v1'
EMPTY = 'unavailable'
REPORTS = (*OBJECTS,EMPTY)
CONDITIONS = ('unavailable','correct','incorrect')
PROJECTED = ('original','first','second','consensus_or_empty')


def prompt(target,j,label):
    need(label in REPORTS and target in OBJECTS and type(j) is int and j in (0,1),'unknown report or action')
    original = base.text(target,bool(j)).splitlines()
    original.insert(1,'Package detector report (may be wrong): '+label.replace('_',' ')+'.')
    return '\n'.join(original)


def build():
    source,prior = held.panel.frozen()
    need(sha(encode(source))==held.PIN,'different hand-backs')
    existing = set(prior)|set(base.frozen()[0]['inputs'])
    rows,inputs,texts = [],{},{}
    for i,s in enumerate(source['rows']):
        refs = {}
        for label in REPORTS:
            refs[label] = {}
            for target in OBJECTS:
                refs[label][target] = []
                for j,k in enumerate(s['refs'][target]):
                    rgb = source['inputs'][k]['rgb']
                    text = prompt(target,j,label)
                    key = tree.question_id(text,rgb)
                    need(key not in existing and key not in inputs and
                         '\n'.join(text.splitlines()[:1]+text.splitlines()[2:])==prior[k],'overlap or changed control')
                    inputs[key] = dict(index=i,rgb=rgb,mode='button',prompt=sha(text.encode()))
                    texts[key] = text
                    refs[label][target].append(key)
        rows.append(refs)
    pilot = sorted(k for k,v in inputs.items() if v['index'] in (0,3))
    rest = sorted(set(inputs)-set(pilot))
    need(len(pilot)==24 and len(rest)==408 and len(set(texts.values()))==12,'unexpected question count')
    return dict(version=VERSION,source=held.PIN,rows=rows,inputs=inputs,pilot=pilot,rest=rest),texts


@lru_cache(None)
def frozen():
    spec,texts = build()
    need(encode(spec)+b'\n'==skill.raw(HERE/'inputs.json'),'changed questions')
    return spec,texts


def packet(k,data):
    return base.p.packet(k,data,frozen())


def chosen_reports(row,old):
    """Available reports depend only on the two letters, not on the object in the scene."""
    names = [EMPTY if old[key]=='INVALID' else base.order('identify',bool(j))['AB'.index(old[key])]
             for j,key in enumerate(row['refs']['identify'])]
    return dict(first=names[0],second=names[1],consensus_or_empty=names[0] if names[0]==names[1] else EMPTY)


def outcomes(row,refs,answers,old):
    modes = dict(unavailable=EMPTY,correct=row['item'],incorrect=OBJECTS[1-OBJECTS.index(row['item'])])
    if old is not None:
        modes.update(original=None,**chosen_reports(row,old))
    def one(label):
        marks = ''
        for target in OBJECTS:
            correct = base.expected(row,target)
            for j in range(2):
                if label is None:
                    word = old[row['refs'][target][j]]
                else:
                    word = answers[refs[label][target][j]]
                if word=='INVALID':
                    marks += '-'
                else:
                    actual = base.order(target,bool(j))['AB'.index(word)]
                    marks += '+' if actual==correct else 'x'
        return marks
    return {k:one(label) for k,label in modes.items()}


def metrics(values,pairs):
    n = len(values)
    marks = ''.join(values)
    return dict(correct=fraction(marks.count('+'),4*n),invalid=marks.count('-'),
                both_requests=fraction(sum(v[j]==v[j+2]=='+' for v in values for j in (0,1)),2*n),
                both_orders=fraction(sum(v[j:j+2]=='++' for v in values for j in (0,2)),2*n),
                all_four=fraction(values.count('++++'),n),
                both_packages=fraction(sum(values[a][j]==values[b][j]=='+' for a,b in pairs for j in range(4)),4*len(pairs)),
                complete_pairs=fraction(sum(values[a]==values[b]=='++++' for a,b in pairs),len(pairs)))


def flips(before,after):
    # Fixed target and action order: for two legal choices a change of correctness is a change of action.
    labels = Counter(zip(''.join(before),''.join(after),strict=True))
    n = sum(labels.values())
    valid = sum(v for k,v in labels.items() if '-' not in k)
    return dict(scheduled=n,legal=valid,changed=fraction(labels['+','x']+labels['x','+'],valid),
                gained=labels['x','+']+labels['-','+'],lost=labels['+','x']+labels['+','-'],
                both_correct=labels['+','+'],both_wrong=labels['x','x'],any_invalid=n-valid)


def score(answers,old=None):
    spec,_ = frozen()
    need(type(answers) is dict and set(answers)==set(spec['inputs']) and
         all(a in ('A','B','INVALID') for a in answers.values()),'incomplete or noncanonical report answers')
    if old is not None:
        held.panel.score(old)
    rows = held.panel.frozen()[0]['rows']
    cases = [outcomes(s,r,answers,old) for s,r in zip(rows,spec['rows'],strict=True)]
    def group(name):
        slots = [i for i,r in enumerate(rows) if r['split']==name or (name=='transfer' and r['split'].endswith('_transfer'))]
        pairs = base.pairs([rows[i] for i in slots])
        cols = {k:[cases[i][k] for i in slots] for k in cases[0]}
        changes = [('unavailable','correct'),('correct','incorrect'),('unavailable','incorrect')]
        if old is not None:
            changes += [('original',k) for k in cols if k!='original']
        return dict(states=len(slots),pairs=len(pairs),scores={k:metrics(v,pairs) for k,v in cols.items()},
                    contrasts={a+'_to_'+b:flips(cols[a],cols[b]) for a,b in changes})
    return dict(version=VERSION,roster=sha(encode(spec)),baseline=sha(encode(old)) if old is not None else None,
                report_questions=len(answers),new_physical_trials=0,cases=cases,
                splits={k:group(k) for k in held.panel.SPLITS},transfer=group('transfer'))


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        tree.save(HERE/'inputs.json',build()[0])
    print(sha(encode(frozen()[0])))
