"""Offline regression: key joins, NC, floor effects and reversal within identical marginals."""
from copy import deepcopy
from itertools import product
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import recount342 as a
from recount342 import joint as j, encode, pin


def fixture(profile='native'):
    reg = j.enrollment(profile,pin('synthetic test worker'))
    records = [dict(track=t,episode_id=e,strict=True) for e,t in product(reg['episode_ids'],reg['tracks'])]
    return dict(registration=reg,rows=records)


class Matching(unittest.TestCase):
    def test_masks_and_floor(self):
        data = j.four([''.join(b) for b in product('01',repeat=4)])
        self.assertEqual(set(data['patterns'].values()),{1})
        self.assertEqual(data['joint_loss_given_three'],j.rate(1,2))
        self.assertEqual(data['joint_pass_despite_other_failure'],7)
        self.assertIsNone(j.four(['0000'])['joint_loss_given_three']['fraction'])
        self.assertEqual(j.four(['1111'])['joint_loss_given_three']['fraction'],0.)
        for words in ([],['111-'],['111'],[1111]):
            with self.assertRaises(ValueError):
                j.four(words)

    def test_same_totals_different_cases(self):
        x,y = j.four(['1111','0000']),j.four(['1110','0001'])
        self.assertEqual(x['passed'],y['passed'])
        self.assertNotEqual(x['joint_loss_given_three'],y['joint_loss_given_three'])
        self.assertEqual(y['shifted_timing']['lost'],1)
        self.assertEqual(y['shifted_timing']['gained'],1)

    def test_keyed_not_positional(self):
        d = fixture()
        _,pairs,extra = j.schedule()
        ref = pin(d['registration'])
        for r in d['rows']:
            if r['track']==j.LIVE and r['episode_id'] in (pairs[0][1]['episode_id'],extra[-1]):
                r['strict'] = False
        first = j.score(d,ref,pin(d))['tracks']
        d['rows'].reverse()
        self.assertEqual(first,j.score(d,ref,pin(d))['tracks'])
        cell = first[j.LIVE]
        self.assertEqual(cell['all_39']['after'],37)
        self.assertEqual(cell['no_shift_control_9']['after'],8)
        self.assertEqual(cell['matched']['joint_loss_given_three'],j.rate(1,15))
        self.assertEqual(cell['leave_one_task_out'][pairs[0][0]['task_uid']]['all_pass'],12)
        self.assertEqual(first['synthetic_100ms']['matched']['all_pass'],15)

    def test_broken_assignment(self):
        for key in ('seed','max_steps','instruction','pair_group_id','task_uid','primary_targets'):
            rows = deepcopy(j.schedule()[0])
            next(r for r in rows if r['probe']==j.SHIFT)[key] = 'different'
            with self.subTest(key=key),self.assertRaises(ValueError):
                j.align(rows)

    def test_incomplete_or_extra_data(self):
        for bad in ('duplicate','partial','sign','foreign','integer','model','order','plan','extra','no-track'):
            d = fixture()
            rows = d['rows']
            reg = d['registration']
            if bad=='duplicate':rows[0] = rows[1]
            if bad=='partial':rows.pop()
            if bad=='foreign':rows[-1]['episode_id']='unregistered'
            if bad=='integer':rows[-1]['strict']=1
            if bad=='model':rows[-1]['model']='different'
            if bad=='order':reg['episode_ids'].reverse()
            if bad=='extra':d['another_policy']={}
            if bad=='no-track':rows[-1]['track']='inferred'
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                j.score(d,'0'*64 if bad=='plan' else pin(reg),'0'*64 if bad=='sign' else pin(d))
        with self.assertRaises(ValueError):
            json.loads('{"strict":true,"strict":false}',object_pairs_hook=j.unique)

    def test_portable_cli(self):
        src = Path(j.__file__)
        d = fixture('pose_tool')
        args = [sys.executable,'-B','-I','-S',str(src)]
        reg = json.loads(subprocess.check_output(args+['--register','pose_tool','--participant',pin('synthetic test worker')]))
        self.assertEqual(d['registration'],reg['registration'])
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'sample.json'
            path.write_bytes(encode(d))
            report = json.loads(subprocess.check_output(args+['--panel',str(path),'--plan',reg['plan'],'--seal',pin(d)]))
        self.assertEqual(list(report['tracks']),[j.LIVE])
        self.assertEqual(report['tracks'][j.LIVE]['matched']['all_pass'],15)

    def test_full_example(self):
        report = a.report()
        self.assertEqual(pin(report),'31bf4a6f7149b85f2d6118a1a21ef0b4093e054e20108ab619d4aacf96dbc7e4')
        self.assertEqual(report,j.load(HERE/'cards.json'))
        nc = 0
        for m in report['native'].values():
            core = m['core']
            h = core['success_hist_0_to_5']
            self.assertEqual((sum(h),sum(i*k for i,k in enumerate(h))),(20,core['strict']))
            for result in core['probes'].values():
                nc += result['nc']
                self.assertEqual(result['matched'] is None,result['nc']==result['planned'])
                if result['matched'] is not None:
                    self.assertEqual(result['planned'],result['matched']['n'])
        self.assertEqual(nc,345)
        self.assertEqual(len(report['native']),10)
        self.assertEqual(report['pose_agent']['tracks'][j.LIVE]['matched']['patterns']['0000'],15)
