"""Offline falsification only. No access to private references, GPUs or the simulator."""
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_paired_recovery as a

ACTOR = a.pin('synthetic selector; never a participant')


def fixture(rule):
    reg = a.registration(ACTOR)
    records = []
    controls = a.base.sources()[2]
    for n,j in enumerate(reg['jobs']):
        fault = j['fault'] is not None
        decision = rule(fault)
        name = a.base.arm(j['slot'],j['fault'],decision)
        r = deepcopy(controls[j['index'],j['first'],name])
        r['key'] = r['motion']['key'] = j['key']
        r['replayed'] = a.pin(r['motion'])
        if decision and fault:
            r['wire']['first_request_change'] = j['at']
        r['turn'] = dict(packet=j['packet'],header=j['header'],value=decision,wait_ns=n+1)
        records.append(r)
    return dict(registration=reg,records=records)


def run(doc):
    return a.score(doc,ACTOR,a.pin(doc['registration']),a.pin(doc))


class Paired(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.correct = fixture(lambda x:x)

    def test_committed_example(self):
        card = a.example('2b')
        v = card['overall']
        self.assertEqual((v['outage_switch'],v['changed'],v['strict'],v['rescue'],v['opportunity']),(1,1,2,0,6))
        self.assertEqual(v['behaviors']['selective'],0)
        self.assertEqual(card['totals']['sim_ns'],448_000_000_000)
        self.assertFalse(card['certified'] or card['new_rollouts'])

    def test_identical_visual_inputs(self):
        small,large = (a.example(size) for size in ('2b','8b'))
        self.assertEqual(large['overall']['behaviors']['always_off'],8)
        self.assertEqual(large['overall']['rescue_rate'],a.rate(0,6))
        self.assertEqual(a.pin(small),'9901b324956781fc815df235ef28b6886abe9993d38c31567ac6b2385352e391')
        for x,y in zip(small['pairs'],large['pairs'],strict=True):
            for k in ('index','first','slot','playback','servo','strict','opportunity'):
                self.assertEqual(x[k],y[k])
        d = deepcopy(self.correct)
        d['records'][0] = a.project(a.archived('8b')[0][0][1])
        with self.assertRaisesRegex(ValueError,'borrowed'):
            run(d)

    def test_unconditional_is_not_selective(self):
        for rule,switch,fp,n in ((lambda x:x,8,0,8),(lambda x:True,8,8,0),(lambda x:False,0,0,0),
                                 (lambda x:not x,0,8,0)):
            out = run(fixture(rule))
            v = out['overall']
            self.assertEqual((v['outage_switch'],v['sham_switch'],v['behaviors']['selective']),(switch,fp,n))
            self.assertEqual(v['rescue_rate'],a.rate(6 if switch else 0,6))
            self.assertEqual([x['opportunity'] for x in out['stages']],[3,3])
            self.assertIsNone(a.rate(0,0)['fraction'])

    def test_commitment_and_borrowing(self):
        d = self.correct
        seal = a.pin(d)
        c = a.pin(d['registration'])
        for args in ((ACTOR,c,a.pin('wrong')),(ACTOR,a.pin('wrong'),seal),(a.pin('wrong'),c,seal)):
            self.assertRaises(ValueError,a.score,d,*args)
        borrowed = deepcopy(d)
        j,r = a.archived('2b')[0][0]
        borrowed['records'][0] = a.project(r)
        with self.assertRaisesRegex(ValueError,'borrowed'):
            run(borrowed)

    def test_reject_control_corruption(self):
        row = next(i for i,j in enumerate(self.correct['registration']['jobs']) if j['fault'])
        for field,key,value in [('turn','wait_ns',True),('turn','wait_ns',120_000_000_000),
              ('turn','packet',a.pin(0)),('turn','header',a.pin(0)),('turn','value',1),('turn','value',False),
              ('host','retired',[140]),('host','captures',36),('host','hits',17),('host','ticks',559),
              ('host','wall_ns',240_000_000_000),('host','physical_ns',1),('wire','first_request_change',141),
              ('wire','first_write_change_after',159),('wire','changed',[]),('motion','states',a.pin(1))]:
            d = deepcopy(self.correct)
            d['records'][row][field][key] = value
            with self.subTest(field=field,key=key,value=value):
                self.assertRaises(ValueError,run,d)
        d = deepcopy(self.correct)
        d['records'][0]['host']['photos'][0] = a.pin(0)
        self.assertRaises(ValueError,run,d)
        d = deepcopy(self.correct)
        r = d['records'][0]
        r['motion']['signals'][-1][8] += 1
        r['replayed'] = a.pin(r['motion'])
        self.assertRaises(ValueError,run,d)

    def test_position_and_key_integrity(self):
        d = deepcopy(self.correct)
        d['registration']['jobs'][0]['first'] ^= 1
        self.assertRaises(ValueError,run,d)
        d = deepcopy(self.correct)
        rows = d['records']
        rows[1] = rows[0]
        self.assertRaises(ValueError,run,d)
        rows.pop()
        self.assertRaises(ValueError,run,d)
        results = run(self.correct)
        self.assertEqual(a.pairs(results['rows'][::-1]),results['pairs'])
        self.assertRaises(ValueError,a.pairs,results['rows'][:-1])

    def test_reports(self):
        out = run(self.correct)
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)/'run'
            a.export(out,folder)
            self.assertRaises(FileExistsError,a.export,out,folder)
            a.export(out,folder,True)
            page = (folder/'report.html').read_text(encoding='utf8')
            self.assertIn(a.pin(out),page)
            self.assertEqual(page.count('<tr>'),9)
            self.assertNotIn('<script',page)
            self.assertEqual(len((folder/'pairs.csv').read_bytes().splitlines()),9)
            (folder/'card.json').write_bytes(b'{}')
            self.assertRaises(ValueError,a.export,out,folder,True)


if __name__=='__main__':
    unittest.main()
