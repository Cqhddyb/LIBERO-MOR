"""No physical execution. The CLI fixtures are two pre-existing transport controls."""
from copy import deepcopy
import csv
import io
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parents[2]/'scripts'
sys.path.insert(0,str(SCRIPT))
import vla_diag_rua_report as m
from vla_diag_rua_report import digest, rua


def args(panel):
    stem,pin,seal = rua.EXAMPLES[panel]
    return (str(m.SHARED/(stem+'.json')),pin,str(m.SHARED/(stem+'.json.gz')),seal)


class Report(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.contacts = m.read_batch(*args('contacts'))
        cls.pairs = m.read_batch(*args('pairs'))
        cls.cat = rua.catalog('contacts')
        cls.card = m.assemble(cls.cat,[cls.contacts])

    def test_separate_transport_panels_via_cli(self):
        with TemporaryDirectory() as tmp:
            for name,n,mode in [('contacts',4,'inclusive'),('pairs',2,'low_impact')]:
                dest = Path(tmp)/name
                for command in ('--out','--verify'):
                    with patch.object(sys,'argv',['report','--batch',*args(name),command,str(dest)]):
                        m.main()
                card = m.read(dest/'card.json')
                self.assertEqual((card['panel'],card['source'],card['relaxed_rule']), (name,'transport_fixture',mode))
                self.assertEqual(card['transport']['replays'],n)
                self.assertIsNone(card['timing']['model'])
                self.assertEqual(card['summary']['requests'],n)
                self.assertEqual(len(list(csv.DictReader(io.StringIO(m.request_csv(card))))),n)
                same = card['submitted']['outcomes']['identical_except_instruction']
                self.assertEqual(same is None,name=='pairs')
                self.assertIn('固定传输对照',m.html(card))
                self.assertNotIn('<script',m.html(card))

    def test_changed_digests(self):
        plan,pin,ev,seal = self.contacts
        for pack in ((plan,'0'*64,ev,seal),(plan,pin,ev,'0'*64),(plan,pin,self.pairs[2],self.pairs[3])):
            with self.assertRaises(ValueError):
                m.assemble(self.cat,[pack])

    def test_disjoint_and_same_actor(self):
        plan,pin,ev,seal = deepcopy(self.contacts)
        plan['actor']['config'] = '0'*64
        for pack in (self.pairs,self.contacts,(plan,digest(plan),ev,seal)):
            with self.assertRaisesRegex(ValueError,'repeated reset|mixed actor or protocol'):
                m.assemble(self.cat,[self.contacts,pack])

    def test_missing_and_drift_with_new_seal(self):
        edits = (lambda e:e['traces'][1].pop('replayed'),lambda e:e['records'].pop(),
                 lambda e:e['traces'][1]['grants'].clear(),lambda e:e['traces'][0]['camera'].update(hits=99),
                 lambda e:e['records'][0].update(wait_ns=0))
        for fn in edits:
            plan,pin,ev,seal = deepcopy(self.contacts)
            fn(ev)
            self.assertNotEqual(digest(ev),seal)
            with self.assertRaises(ValueError):
                m.assemble(self.cat,[(plan,pin,ev,digest(ev))])

    def test_no_overwrite_or_foreign_files(self):
        with TemporaryDirectory() as tmp:
            dest = Path(tmp)/'report'
            m.publish(self.card,dest)
            with self.assertRaises(FileExistsError):
                m.publish(self.card,dest)
            for name in ('card.json','requests.csv','index.html','other.txt'):
                path = dest/name
                before = path.read_bytes() if path.exists() else None
                path.write_bytes(b'changed')
                with self.assertRaises(ValueError):
                    m.publish(self.card,dest,True)
                if before:
                    path.write_bytes(before)
            self.assertEqual((dest/'other.txt').read_bytes(),b'changed')

    def test_own_versus_seen_elsewhere_and_long_horizon(self):
        trace = dict(grants=[],camera=dict(requests=56,hits=0))
        row = dict(side=0,axis='order',start='a',surface='study',source='402',items=['a','b','c'],
                   relations=[['align_depth','a','c'],['align_depth','b','c']])
        grade = dict(strict=False,nominal20=True,low_impact=False)
        t = dict(sim_ns=28_000_000_000,strict=False,switches=0)
        for values,goal in [([1,0],'other_only'),([1,1],'absent')]:
            r = m.classify(row,grade,values,'low_impact',1,trace,t)
            self.assertEqual((r['goal'],r['ticks'],r['nominal20']),(goal,560,True))

    def test_sealed_example_outputs(self):
        card = m.read(HERE/'example/card.json')
        self.assertEqual(digest(card),'ab9015528424bc3ce31a1978a58a2c97b05a1f26837c16b6945e6bfe5aff866f')
        self.assertEqual(card['goal'],dict(strict=15,other_only=0,absent=1))
        self.assertEqual(card['timing']['within_and_over'],14)
        self.assertEqual(card['transport']['redelegated'],112)
        self.assertEqual(len(card['batches']),2)
        m.publish(card,HERE/'example',True)


if __name__=='__main__':
    unittest.main()
