"""Rebuild the non-exclusive endpoint and exposure card from verified receipts."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import archive348 as a
import vla_diag_atlas_contact_cost as cost


def rebuild():
    plan, log = a.inputs()
    card = cost.score(plan, a.PLAN, log, a.EVENTS, a.singles())
    a.require(card['denominators'] == dict(requests=820, starts=205, goals=30, cells=116, excluded_joint=674),
              'not the registered intersection')
    return card


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    card = rebuild()
    stored = a.HERE/'contact.json'
    if args.write:
        with stored.open('xb') as out:
            out.write(a.encode(card)+b'\n')
    a.require(a.encode(card) == a.encode(a.read(stored)), 'published contact card differs')
    cost.display(card)
