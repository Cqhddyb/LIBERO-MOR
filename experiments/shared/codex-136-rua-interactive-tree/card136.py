"""Check template responses by public text and reconstructed state; never read a pixel here."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_tree as tree
from vla_diag_rua_tree import encode, need, save, sha, skill
import worker136 as template

PIN = '11b4833d5c72b1659d54f4542a75e279e0d5187de96937d34db63ec98c3bedf3'
PILOT = '40a691719678fe0335f925a1c336a4b47d88c4dd2c6d89469d54aa2a3b236e64'


def audit(data):
    bank = tree.Tree()
    need(bank.pin==PIN and set(data)==set(template.MODES),'changed profile or control panel')
    need(sha(encode(data['delegate']['submission'])+b'\n')==PILOT,'changed pilot')
    cards = {}
    for mode,record in data.items():
        rows,answers = bank.play(lambda k,text,rgb:template.decide(text,mode))
        expected = bank.transcript(answers)
        need(set(record)=={'submission','transport'} and record['submission']==expected,'unexpected template response')
        timing = record['transport']
        calls = timing['calls']
        need([c['question'] for c in calls]==list(answers) and
             all(set(c)=={'question','wait_ns'} and type(c['wait_ns']) is int and c['wait_ns']>0 for c in calls)
             and timing==dict(calls=calls,total_wait_ns=sum(c['wait_ns'] for c in calls),pace=False),
             'wrong execution ledger')
        result = bank.score(expected)
        need(result==bank.report(rows,answers),'offline scoring disagrees')
        cards[mode] = result
    return dict(roster=PIN,ledger=sha(encode(data)+b'\n'),controls=cards,reconstructed_8b=bank.original())


def check():
    report = audit(skill.read(HERE/'controls.json'))
    need(encode(report)+b'\n'==skill.raw(HERE/'card.json'),'changed Tree-40 card')
    return report


def display(report):
    for name,p in [('archived-8B',report['reconstructed_8b']),*report['controls'].items()]:
        g = p['transfer']
        print('Tree-40 |',name,'| strict',tree.fmt(g['combined']['strict_given_terminal']),
              '| appropriate',tree.fmt(g['appropriate_both']),
              '| empty retry',tree.fmt(g['normal']['retry_with_empty_fingers']))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--export',type=Path,nargs=3,metavar=('DELEGATE','DIRECT','OPENING'))
    args = ap.parse_args()
    if args.export:
        data = {name:dict(submission=tree.load_submission(root/'answers.json'),transport=skill.read(root/'transport.json'))
                for name,root in zip(template.MODES,args.export,strict=True)}
        result = audit(data)
        for name,root in zip(template.MODES,args.export,strict=True):
            need(result['controls'][name]==skill.read(root/'card.json')==skill.read(root/'recount.json'),
                 'offline check missing or mismatched')
        save(HERE/'controls.json',data)
        save(HERE/'card.json',result)
    display(check())
