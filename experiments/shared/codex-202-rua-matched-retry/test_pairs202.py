"""Portable paired-start controls: synthetic outcomes, never actual benchmark scores."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_crossover as api


def sample(differences):
    plan = dict(schema=api.VERSION,policies=dict(a=dict(profile=api.digest('left'),chunk=12),
                                               b=dict(profile=api.digest('right'),chunk=10)),anchors=[])
    starts,rows = [],[]
    for i,delta in enumerate(differences):
        unit = dict(start=api.digest(['start',i]),request=api.digest(['request',i]))
        starts.append(unit)
        for j,source in enumerate(('a','b')):
            def tag(k):
                return api.digest([i,j,k])
            unit[source] = tag('parent')
            m = dict(parent=tag('parent'),source=source,first_input=tag('input'),
                     prefix={k:tag(k) for k in ('commands','states','end')},**{k:tag(k) for k in api.ARMS})
            plan['anchors'].append(m)
            for arm in api.ARMS:
                retry = arm!='hold'
                passed = retry and abs(delta)>j and (arm==source)==(delta<0)
                rows.append(dict(parent=m['parent'],key=m[arm],prefix=m['prefix'],arm=arm,motion=tag(arm+'-record'),
                                 first_input=m['first_input'] if retry else None,skill=plan['policies'][arm]['profile']
                                 if retry else None,tick=280,horizon=560,hz=20,calls={'hold':0,'a':24,'b':28}[arm],
                                 contact=False,window=('1' if passed else '0')*10))
    return plan,starts,rows


class PairedStarts(unittest.TestCase):
    def test_every_bin_and_equal_usage(self):
        plan,units,rows = sample([-2,-1,0,1,2,2])
        pin = api.register_starts(plan,units)
        report = api.paired_score(plan,pin,units,rows[::-1])
        item = report['strict']['paired']
        self.assertEqual((item['starts'],item['returns'],item['delta_successes']),(6,12,2))
        self.assertEqual(item['starts_by_delta'],{'-2':1,'-1':1,'0':1,'1':1,'2':2})
        self.assertAlmostEqual(item['switch_minus_same_pp'],100/6)
        self.assertEqual(report['supported']['paired']['interval95_pp'],[0,0])
        for arm in ('same','switch'):
            r = report['strict']['policies'][arm]
            self.assertEqual((r['skill_calls'],r['allocation']),(312,dict(hold=0,a=6,b=6)))

    def test_pair_is_unit_not_each_return(self):
        a = api.paired_contrast([-2,2])
        b = api.paired_contrast([0,0])
        self.assertEqual(a['interval95_pp'],[-100,100])
        self.assertEqual(b['interval95_pp'],[0,0])
        self.assertEqual(a['switch_minus_same_pp'],b['switch_minus_same_pp'])
        self.assertIsNone(api.paired_contrast([1])['interval95_pp'])
        self.assertEqual(api.paired_contrast([2,-1,0]),api.paired_contrast([-1,0,2]))
        for bad in ([],[True],[3],[-3],[1.0]):
            self.assertRaises(ValueError,api.paired_contrast,bad)

    def test_freeze_binds_each_partner(self):
        plan,units,rows = sample([-2,2])
        pin = api.register_starts(plan,units)
        self.assertNotEqual(pin,api.register(plan)[0])
        for key in ('request','start','a','b'):
            bad = deepcopy(units)
            bad[1][key] = bad[0][key]
            self.assertRaises(ValueError,api.register_starts,plan,bad)
        rerouted = deepcopy(units)
        rerouted[1]['a'],rerouted[0]['a'] = rerouted[0]['a'],rerouted[1]['a']
        self.assertRaises(ValueError,api.paired_score,plan,pin,rerouted,rows)
        self.assertRaises(ValueError,api.paired_score,plan,pin,units,rows[:-1])
        self.assertRaises(ValueError,api.paired_score,plan,api.digest(plan),units,rows)
        self.assertRaises(ValueError,api.register_starts,plan,units[:1])
        units[0]['a'],units[0]['b'] = units[0]['b'],units[0]['a']
        self.assertRaises(ValueError,api.register_starts,plan,units)

    def test_standalone(self):
        plan,units,rows = sample([2,2])
        with TemporaryDirectory() as folder:
            for name,doc in [('plan',plan),('branches',rows),('pairs',units)]:
                (Path(folder)/(name+'.json')).write_text(json.dumps(doc),encoding='utf8')
            argv = [sys.executable,'-I','-S',api.__file__]
            flags = [folder,'--starts',str(Path(folder)/'pairs.json')]
            pin = subprocess.check_output(argv+['freeze',*flags],text=True,timeout=10).strip()
            out = json.loads(subprocess.check_output(argv+['score',*flags,'--pin',pin],timeout=10))
            self.assertEqual(out['strict']['paired']['interval95_pp'],[100,100])
