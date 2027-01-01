import csv
from io import StringIO
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_report as app
from vla_diag_rua_report import process,rua


def blank(n=280):
    return [[0]*14+[7,3] for _ in range(n)]


def pair(z,side=0,code='367',fake=None):
    axis = rua.pairs.pairs.AXIS[code]
    reset = dict(gap_um=90000,gaps_um=[90000,-90000])
    g,_ = rua.pairs.pairs.judge(dict(axis=axis,code=code,screen=dict(start=reset)),side,z)
    g.update(fake or {})
    item = dict(axis=axis,side=side,request='q')
    record = dict(binding=dict(request='q'),signals=z)
    return process.criteria(item,reset,record,g)


def touch(ticks,side=0):
    z = [[0]*14+[7,7,0,50000] for _ in range(280)]
    for t in ticks:
        z[t][12:14] = [1<<(side//2),1<<(2*(side//2))]
    return z


def count(z,side=0):
    g = rua.contacts.judge(z,side)
    item = dict(axis='count',side=side,request='q')
    return process.criteria(item,None,dict(binding=dict(request='q'),signals=z),g)


class Decompose(unittest.TestCase):
    def test_both_mover_directions_and_disturbed_reference(self):
        for side in (0,1):
            for code in ('367','373'):
                z = blank()
                z[0][12] = 1<<side
                for r in z:
                    r[4*side] = (1-2*side)*70000
                self.assertEqual(process.failures(pair(z,side,code)),[])
                z[-1][4*(1-side)] = 1-2*side
                self.assertEqual(process.failures(pair(z,side,code)),['depth20'])
                z[-1][4*side] += 2*side-1
                z[-1][4*(1-side)] = 2*side-1
                self.assertEqual(process.failures(pair(z,side,code)),['position20'])

    def test_fork_and_tail(self):
        for side in (0,1):
            z = blank()
            for r in z:
                r[8] = (2*side-1)*90000
                r[15] = 1<<side
            z[0][12] = z[-21][12] = 4
            self.assertFalse(process.failures(pair(z,side,'400')))
            z[-20][12] = 4
            z[-20][14] = 3
            self.assertEqual(process.failures(pair(z,side,'400')),['clear20','support20'])
            z[-1][12] = 1
            self.assertIn('no_other',process.failures(pair(z,side,'400')))

    def test_order_and_previous_breach(self):
        for side in (0,1):
            z = blank(560)
            self.assertIsNone(pair(z,side,'389')['preserved'])
            for q,i in enumerate((side,1-side)):
                z[100*q][12] = 1<<i
                for r in z[100*q:]:
                    r[4*i] = 90000*(1-2*i)
            self.assertEqual(process.failures(pair(z,side,'389')),[])
            self.assertEqual(process.failures(pair(z,1-side,'389')),['order'])
            z[50][12] = 1<<side
            self.assertEqual(process.failures(pair(z,side,'389')),['preserved'])

    def test_touch_gaps_and_short_contact(self):
        for role in (1,3):
            right = touch([1,2,3,24,25,26],role)
            self.assertFalse(process.failures(count(right,role)))
            self.assertEqual(process.failures(count(touch([1,2,3,23,24,25],role),role)),['count'])
            self.assertEqual(process.failures(count(touch([1,2,3,24,25],role),role)),['pad3'])
            missing = count(touch([],role),role)
            self.assertFalse(missing['count'])
            self.assertIsNone(missing['pad3'])

    def test_incidental_touch_does_not_imply_strict(self):
        z = touch([1,2,3])
        z[10][12] = 2
        self.assertTrue(rua.contacts.judge(z,0)['inclusive'])
        self.assertEqual(process.failures(count(z)),['no_other'])
        z[-1][17] -= 1
        z[-1][16] = 1
        self.assertEqual(process.failures(count(z)),['high20','no_other','separate'])

    def test_bad_records_and_grade(self):
        for args in (dict(strict=True),dict(relation20=True),dict(safe=False),dict(contact_progress_um=1000)):
            with self.assertRaises(ValueError):
                pair(blank(),fake=args)
        with self.assertRaises(ValueError):
            process.contacts([],0,{})
        with self.assertRaises(ValueError):
            process.alignment([],0,{},'reference',{})

    def test_optional_coverage(self):
        rows = [dict(axis='count',criteria=count(touch([])),strict=False),
                dict(axis='count',criteria=count(touch([1,2])),strict=False)]
        data = process.summarize(rows)['count']['by_criterion']
        self.assertEqual(data['pad3'],dict(failed=1,applicable=1))
        self.assertEqual(data['count'],dict(failed=1,applicable=2))

    def test_example_and_v1(self):
        folder = HERE/'example'
        v2 = app.read(folder/'card.json')
        app.publish(v2,folder,True)
        rows = list(csv.DictReader(StringIO(app.request_csv(v2))))
        bad = [r for r in rows if r['failed_checks']]
        self.assertEqual([(r['group'],r['side'],r['failed_checks']) for r in bad],
                         [('400-53','0','depth20;position20')])
        self.assertEqual(v2.pop('criterion_breakdown'),process.summarize(v2['rows']))
        for r in v2['rows']:
            r.pop('criteria')
        v2['schema'] = 'atlas-rua-report-v1'
        app.publish(v2,HERE.parent/'codex-427-rua-user-report/example',True)


if __name__=='__main__':
    unittest.main()
