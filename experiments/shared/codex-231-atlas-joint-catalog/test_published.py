from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import audit231 as audit
from audit231 import catalog as c


class Release(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.card,cls.rows = c.catalog()

    def test_independent_recount(self):
        self.assertEqual(audit.recount(self.card,self.rows),
                         '3f483b464e892cfd76f389becb22ee33bf97e12086a908f00f3fc0b5f15772fb')
        names = [(n,sha256(b).hexdigest()) for n,b in c.files(self.card,self.rows)]
        self.assertEqual(len(names),len({n for n,_ in names}))
        self.assertEqual(len(names),1361)
        self.assertEqual(names[-1],('index.json','8ebffdc9b7a9148a1e280d5d73ddbf6636b6d264314cbc72d9a61b9f5b0e174b'))

    def test_multiplicity(self):
        card = self.card
        self.assertEqual(card['total']['semantics'],320)
        for k in ('requests_per_start','requests_per_semantic'):
            self.assertEqual(sum(int(size)*n for size,n in card[k].items()),card['total']['requests'])
        self.assertEqual(sum(card['requests_per_start'].values()),card['total']['starts'])
        self.assertEqual(sum(card['requests_per_semantic'].values()),card['total']['semantics'])
        self.assertEqual(card['common_semantics']['original+low'],card['by_layer']['low']['semantics'])

    def test_pilot_no_double_counting(self):
        lookup = {d['task']['request_id']:(d,text) for d,text in self.rows}
        self.assertEqual(len(lookup),len(self.rows))
        for d,text in c.catalog('pilot')[1]:
            self.assertEqual((d,text),lookup[d['task']['request_id']])

    def test_isolated_export(self):
        with TemporaryDirectory() as root:
            prefix = [sys.executable,'-B','-I','-S',str(Path(c.__file__).resolve()),'--part','pilot']
            a = subprocess.check_output([*prefix,'--out','export'],cwd=root)
            b = subprocess.check_output([*prefix,'--check','export'],cwd=root)
            self.assertEqual(a,b)
            self.assertEqual(audit.verify('pilot',Path(root)/'export'),
                             '371bdca69f88fa022b4358b0dbf025c398de665efca1f36eee5994dce9a02102')
