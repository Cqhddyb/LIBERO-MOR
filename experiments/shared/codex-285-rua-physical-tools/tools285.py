"""Offline physical attribution for a sealed external visual router. Never transmits observations."""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import audit285 as audit
from audit285 import dump,pin,read,require,router,physical


def verify():
    result = audit.archived()
    require(pin(result)==pin(read(HERE/'card.json')),'changed reference results')
    return result


def grade(part,participant,doc,seal):
    plan,refs = router.exam.panels()[part]
    choices = router.grade(plan,refs,participant,doc,seal)
    answers = router.check_receipt(plan,participant,doc)
    _,bank = audit.evidence()
    selected = audit.subset(bank,refs)
    table = physical.matrix(refs,selected)
    return dict(part=part,participant=participant,seal=seal,checkpoint_authenticated=False,
                protocol=pin(plan),branches=audit.census(refs,selected)['bank'],
                host_wait_ns=choices['host_wait_ns'],selection=choices['card'],offline=audit.compare(refs,answers,table))


def report(card):
    out = ['Offline fixed-tool attribution (not an online robot SR)',
           'part menu views | selected strict / n | split pairs: selected strict / n | invalid | switch rescues']
    for phase in ('dev','transfer'):
        for menu,views in card[phase]['menus'].items():
            for kind,rec in views.items():
                r = rec['total']
                s = rec['pairs']['split']
                out.append(f"{phase} {menu} {kind} | {r['correct_success']+r['correct_failure']} {r['strict']} / {r['n']}"
                           f" | {s['both_selected']} {s['both_strict']} / {s['n']} | {r['invalid']} | {r['switch_rescue']}")
    return '\n'.join(out)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action',required=True)
    actions.add_parser('verify').add_argument('--json',action='store_true')
    g = actions.add_parser('grade')
    g.add_argument('part',choices=('dev','transfer'))
    g.add_argument('participant')
    g.add_argument('file',type=Path)
    g.add_argument('seal')
    a = parser.parse_args()
    if a.action=='verify':
        card = verify()
        print(dump(card).decode() if a.json else report(card))
    else:
        doc = json.loads(a.file.read_bytes(),object_pairs_hook=router.strict_object)
        print(dump(grade(a.part,a.participant,doc,a.seal)).decode())
