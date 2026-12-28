"""Exercise the published bundle without rebuilding a simulator, including re-signed wrong data."""
from pathlib import Path
import json
from shutil import copytree
from tempfile import TemporaryDirectory
import unittest

import bundle240
import verify240 as v


class Portable(unittest.TestCase):
    """The builder needs the normal source-checkout dependencies; the extracted ZIP does not."""
    @classmethod
    def setUpClass(cls):
        base = TemporaryDirectory()
        cls.addClassCleanup(base.cleanup)
        cls.panel = Path(base.name)
        bundle240.rebuild(cls.panel)

    def test_recount(self):
        lines = v.verify(self.panel).splitlines()
        self.assertEqual(len(lines),19)
        for model in v.PINS:
            labels = [s.split()[1] for s in lines if s.startswith(model+' ')]
            self.assertEqual(labels,['hold','same','switch',*v.ORDERS])

    def mutate(self,path,change,pattern):
        with TemporaryDirectory() as tmp:
            root = copytree(self.panel,Path(tmp)/'copy')
            target = root/path
            target.write_bytes(bundle240.packed(change(v.read(target))))
            checks = root/'checksums.json'
            sums = v.read(checks)
            sums[path] = v.sha256(target.read_bytes()).hexdigest()
            checks.write_bytes(bundle240.packed(sums))
            with self.assertRaisesRegex(ValueError,pattern):
                v.validate(root)

    def test_cannot_substitute_a_model(self):
        self.mutate('2b/card.json',lambda _: v.read(self.panel/'8b/card.json'),'wrong model')

    def test_decisions_cannot_change(self):
        def flip(data):
            menu = data[v.ORDERS[0]]
            first = next(iter(menu))
            menu[first] = 'same' if menu[first]=='hold' else 'hold'
            return data
        self.mutate('2b/choices.json',flip,'changed selection')

    def test_changed_outcome_or_incomplete_set(self):
        self.mutate('2b/branches.json',lambda a:[dict(a[0],contact=not a[0]['contact']),*a[1:]],'changed outcomes')
        self.mutate('2b/branches.json',lambda a:a[:-1],'partial menu')

    def test_duplicate_fields(self):
        with self.assertRaisesRegex(ValueError,'duplicate'):
            json.loads('{"a":1,"a":1}',object_pairs_hook=v.unique)
