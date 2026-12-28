"""Apply the registered routing rules to measured answers, without calling a planner."""
import sys

import rule184 as x
from rule184 import HERE, encode, need, sha, tree
import card181 as parent
from exam181 import MODELS, reference, session, skill

SOURCE = '726db3a2525a0aa86ebe149a69c0f8f6686a839fd388b6660d834dff3f5a7801'


def build():
    a,b = parent.load()
    need(sha(encode(parent.check())+b'\n')==SOURCE,'source card mismatch')
    results = {}
    for m in MODELS:
        rows = a[m]['rows']+b[m]['rows']+reference()[m][1]
        results[m] = x.score(x.cli.transcript(rows,session))
    return dict(source=SOURCE,results=results)


def check():
    doc = build()
    need(encode(doc)==encode(skill.read(HERE/'card.json')),'changed projection')
    return doc


def display(doc):
    for name,data in doc['results'].items():
        print('184 |',name,'| supplied states only; host rules are not unassisted planner choices')
        x.display(data)


if __name__=='__main__':
    if sys.argv[1:]==['--write']:
        tree.save(HERE/'card.json',build())
    display(check())
