"""Offline RUA clock and declaration accounting. No worker, model, simulator or live service."""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
if not (HERE/'vla_diag_rua_scheduled.py').is_file():
    sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import independent256 as independent
import vla_diag_rua_scheduled as audit


def reference():
    binding = independent.verify()
    results = {}
    for split in ('development','transfer'):
        plan,ledger,card = [audit.read(HERE/f'{split}-{name}.json') for name in ('plan','ledger','card')]
        verified = audit.score(plan,ledger,plan_pin=card['plan'],ledger_pin=card['ledger'])
        audit.need(audit.digest(verified)==audit.digest(card),'reference card mismatch')
        results[split] = card['paired']
    return dict(published_projection=binding,reference=results,external=None)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='command',required=True)
    sub.add_parser('verify',help='verify the two included reference panels')
    sub.add_parser('plan',help='commit before running').add_argument('path',type=Path)
    sub.add_parser('ledger',help='hash AFTER physical validation; does not validate raw evidence').add_argument('path',type=Path)
    grade = sub.add_parser('grade',help='grade only your already verified projection')
    for name in ('plan','ledger'):
        grade.add_argument(name,type=Path)
        grade.add_argument('--'+name+'-pin',required=True)
    a = ap.parse_args()
    try:
        if a.command == 'verify':
            result = reference()
        elif a.command == 'plan':
            result = dict(plan_pin=audit.roster(audit.read(a.path)))
        elif a.command == 'ledger':
            result = dict(ledger_pin=audit.digest(audit.read(a.path)))
        else:
            external = audit.score(audit.read(a.plan),audit.read(a.ledger),plan_pin=a.plan_pin,ledger_pin=a.ledger_pin)
            result = dict(reference=None,external=external)
        print(json.dumps(result,allow_nan=False,indent=2,sort_keys=True))
    except (ValueError,TypeError,KeyError,OSError,OverflowError) as exc:
        ap.error(str(exc))


if __name__=='__main__':
    main()
