"""Mutation tests on local copies, plus an artificial, never-executed participant."""
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2]/'scripts')]
import bundle387 as pack
import vla_diag_rua_intent_host as host
import vla_diag_rua_route_consequences as routes


def artificial():
    plan = host.register(host.pin('offline synthetic smoke, not measured'))
    records = []
    fixture = host.read(routes.LEDGER)
    for i, (key, old) in enumerate(zip(plan['keys'], fixture['records'], strict=True)):
        # Only reuse the two input commitments. All output and time fields are synthetic.
        turn = dict(header=old['turn']['header'], packet=old['turn']['packet'],
                    length=1, generated=1, input_tokens=host.pin(['synthetic', i]),
                    output_tokens=host.pin([1]), response=host.sha(b'{"tool":"keep"}'),
                    value='keep', ns=1, wait_ns=i+10)
        records.append(dict(key=key, turn=turn, receipt=host.pin([key, turn])))
    return dict(plan=plan, records=records)


class AuditKit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = pack.sources()
        cls.blob = pack.pack(cls.files)

    def setUp(self):
        self.work = TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        self.root = Path(self.work.name)/'fresh kit'
        with ZipFile(BytesIO(self.blob)) as z:
            z.extractall(self.root)

    def participant(self, ledger, ok=False, seal=None):
        path = self.root.parent/'synthetic.json'
        path.write_bytes(host.enc(ledger)+b'\n')
        target = self.root.parent/'report'
        text = pack.run(self.root, '--ledger', path, '--plan', host.pin(ledger['plan']),
                        '--seal', seal or host.pin(ledger), '--out', target, ok=ok)
        if not ok and not target.exists():
            self.assertEqual(set(self.root.parent.iterdir()), {self.root, path})
        return text

    def test_rebuild_inventory_and_nonmembers(self):
        self.assertEqual(self.blob, pack.pack(dict(reversed(list(self.files.items())))))
        self.assertEqual(len(self.files), 95)
        self.assertFalse(any(Path(k).name == 'release.json' for k in self.files))
        pack.v.validate_tree(self.root)
        (self.root/'scripts'/'extra.py').write_text('raise Exception()', encoding='ascii')
        self.assertIn('unlisted member', pack.run(self.root, ok=False))

    def test_missing_or_changed(self):
        file = self.root/routes.LEDGER.relative_to(HERE.parents[2])
        file.write_bytes(file.read_bytes().replace(b'"redirect"', b'"keep"', 1))
        self.assertIn('changed file', pack.run(self.root, ok=False))
        file.unlink()
        self.assertIn('incomplete package', pack.run(self.root, ok=False))

    def test_forbidden_source_path_and_bytes(self):
        with self.assertRaises(ValueError):
            pack.v.member(self.root, '../README.md')
        with self.assertRaises(ValueError):
            pack.v.inventory(self.files['sources.json']+b' ')
        other = self.root.parent/'bad.zip'
        other.write_bytes(self.blob[:-1]+b'x')
        with self.assertRaisesRegex(ValueError, 'different archive'):
            pack.build(other, True)

    def test_organizer_pins_and_relabel(self):
        sample = host.read(routes.LEDGER)
        self.assertIn('reserved', self.participant(sample))
        fake = artificial()
        self.assertIn('wrong organizer seal', self.participant(fake, seal='f'*64))
        for mismatch in (True, False):
            doc = deepcopy(fake)
            row = doc['records'][0]
            if mismatch:
                row['turn']['packet'] = 'e'*64
            else:
                row['turn'] = sample['records'][0]['turn']
            row['receipt'] = host.pin([row['key'], row['turn']])
            self.assertIn('wrong packet or reused example turn', self.participant(doc))
        self.assertFalse((self.root.parent/'report').exists())

    def test_external_outputs_not_online_scores(self):
        fresh = artificial()
        self.assertIn('Participant intent and lookup only', self.participant(fresh, ok=True))
        out = self.root.parent/'report'
        self.assertEqual({p.name for p in out.iterdir()}, {'intent', 'lookup'})
        card = json.loads((out/'lookup/card.json').read_bytes())
        self.assertEqual(card['routes']['visual']['all']['net_vs_keep'], 0)
        self.assertEqual(card['intent_card']['results']['visual']['changed_pairs']['both_keep'], 32)
        self.assertIn('new external output', self.participant(fresh))
        pack.v.validate_tree(self.root)


if __name__ == '__main__':
    unittest.main()
