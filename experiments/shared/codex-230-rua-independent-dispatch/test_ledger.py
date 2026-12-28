from copy import deepcopy
import unittest

import live230
from plan230 import PLAN, parent, roster, validate


def synthesize():
    doc = dict(part='pilot',plan=PLAN,waves=[])
    for w,old in zip(roster('pilot'),parent('pilot')['waves'],strict=True):
        rows = []
        for i,row in enumerate(old['fleet']):
            row = deepcopy(row)
            row.pop('guard')
            row['episode'] = w['episodes'][i]
            row['ns']['ready'] = row['ns']['submitted']-1
            row['ns']['returned'] = row['ns']['sent']-1
            rows.append(row)
        doc['waves'].append(dict(index=w['index'],rows=rows))
    return doc


class Ledger(unittest.TestCase):
    def test_splits(self):
        self.assertEqual([len(roster(p)) for p in ('pilot','transfer')],[2,8])
        self.assertEqual(len(validate('pilot',synthesize())),64)

    def test_damage(self):
        for edit in (lambda a:a.pop(), lambda a:a.reverse(),lambda a:a[0].update(slot=1),
                     lambda a:a[0]['ns'].update(ready=a[0]['ns']['submitted']),
                     lambda a:a[0]['trace'].update(commands=a[1]['trace']['commands']),
                     lambda a:a[0]['trace']['returned'].pop()):
            data = synthesize()
            edit(data['waves'][0]['rows'])
            with self.assertRaises(ValueError):
                validate('pilot',data)
