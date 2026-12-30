"""Offline validation of the four-table camera receipts. No simulation or model imports."""
import gzip
import json
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_tabletop_frames as api
from vla_diag_rua_tabletop_frames import pin,need

SOURCE = HERE.parent/'codex-267-atlas-tabletop-witness'
PANEL = HERE.parent/'codex-317-rua-tabletop-handback'


def read(p):
    buf = p.read_bytes()
    return json.loads(gzip.decompress(buf) if p.suffix=='.gz' else buf)


@lru_cache(None)
def inputs():
    rows = read(SOURCE/'pilot.json')+read(SOURCE/'rest.json.gz')
    roster = api.orders(read(PANEL/'branches.json.gz'),read(SOURCE/'plan.json.gz'),rows)
    return roster,rows


def order(phase,pilot=None):
    tickets = inputs()[0]
    need((phase=='pilot' and pilot is None) or (phase=='rest' and api.digest(pilot)),'phase or parent')
    return dict(plan=pin(tickets),phase=phase,parent=pilot,ids=list(range(8) if phase=='pilot' else range(8,328)))


def evaluate(first,other=None):
    roster = inputs()[0]
    pilot = api.report(roster[:8],first)
    if other is None:
        return dict(plan=pin(roster),pilot=pilot,full=None)
    return dict(plan=pin(roster),pilot=pilot,remaining=api.report(roster[8:],other),full=api.report(roster,first+other))


if __name__=='__main__':
    need(sys.argv[1:] in (['plan'],['pilot'],['verify']),'expected plan, pilot, or verify')
    if sys.argv[1]=='plan':
        print(order('pilot')['plan'],pin(order('pilot')))
    else:
        first = read(HERE/'pilot.json.gz')
        other = read(HERE/'rest.json.gz') if sys.argv[1]=='verify' else None
        card = evaluate(first,other)
        need(pin(card)==pin(read(HERE/('card.json' if other is not None else 'pilot-card.json'))),'card drift')
        print(pin(card),pin(first),pin(order('rest',pin(first))))
        print(json.dumps(card['full'] or card['pilot'],sort_keys=True))
