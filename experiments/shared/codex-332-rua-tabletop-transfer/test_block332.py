import ast
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import receive332 as a
from receive332 import b, pin


class TransferBlock(unittest.TestCase):
    def test_parent_and_global_indices(self):
        all_ids = set()
        for label in b.PEERS:
            parent = b.parent(label)
            ids = []
            for k in range(40):
                plan = b.plan_for(label,k)
                self.assertEqual(b.check(plan,pin(plan)),label)
                self.assertEqual(plan['parent'],pin(parent))
                self.assertNotIn(pin(plan),all_ids)
                all_ids.add(pin(plan))
                ids.extend(plan['ids'])
            self.assertEqual(ids,list(range(640)))
        self.assertEqual(len(all_ids),80)

    def test_unchanged_execution(self):
        def functions(src):
            return {node.name:ast.dump(node) for node in ast.parse(src).body if isinstance(node,ast.FunctionDef)}
        old = functions(b.source(b.pilot.HERE/'host322.py'))
        new = functions(b.host_source())
        self.assertEqual(old.keys(),new.keys())
        self.assertEqual({k for k in old if old[k]!=new[k]},{'run','preflight'})
        self.assertTrue({'live','rebuild','trial','collect'}<=old.keys())

    def test_relay(self):
        with tempfile.TemporaryDirectory() as tmp:
            peer = Path(tmp).resolve()/'trial-relay'
            peer.write_bytes(b.source(b.pilot.HERE/'relay322.py'))
            for label,identity in b.PEERS.items():
                self.assertEqual(b.freeze(39,identity,peer),b.plan_for(label,39))
                self.assertEqual(a.profile(label).gate(b.pilot.archive(a.profile(label).HERE/'gate.json.gz')),
                                 b.ANCHORS[label])
            peer.write_bytes(b'changed')
            self.assertRaises(ValueError,b.freeze,0,b.PEERS['8B'],peer)

    def test_reject_relabel_and_partial(self):
        plan = b.plan_for('8B',39)
        for k,x in [('ids',list(range(16))),('block',0),('positions',16),('hz',10),('anchor',b.ANCHORS['2B']),
                    ('parent',pin(b.parent('2B'))),('questions',b.plan_for('8B',0)['questions'])]:
            changed = deepcopy(plan)
            changed[k] = x
            self.assertRaises(ValueError,b.check,changed,pin(changed))
        self.assertRaises(ValueError,b.check,plan,pin(b.plan_for('8B',38)))
        self.assertRaises(ValueError,b.validate,plan,[])

    def test_reject_pilot_even_with_a_valid_pilot_seal(self):
        for label in b.PEERS:
            mod = a.profile(label)
            ledger,worker,receipt = a.large.read(mod.HERE/'pilot')
            self.assertRaises(ValueError,a.receive,ledger,worker,receipt,pin(b.plan_for(label,0)),pin(receipt))
            with self.assertRaises((KeyError,ValueError)):
                a.receive(ledger,worker,receipt,receipt['plan'],pin(receipt))


if __name__=='__main__':
    unittest.main()
