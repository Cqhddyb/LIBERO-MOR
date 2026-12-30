"""No simulator or learned primitive files needed."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run339 as run
from run339 import Actor, audit, vision, oc, pin, encode


class Crossed(unittest.TestCase):
    def test_source_isolation(self):
        plan = run.contract()
        self.assertEqual(audit.read(audit.HERE/'fit.json')['plan'],pin(audit.q.train.plan()))
        self.assertEqual(len(plan['jobs']),16)
        self.assertEqual(plan, __import__('json').loads(encode(plan)))
        self.assertEqual([j['id'] for j in plan['jobs']],
            [k+a for k,order in zip(audit.TAGS,('ABCD','BCDA','CDAB','DABC')) for a in order])
        for j in plan['jobs']:
            desc = audit.atlas.SCENES[run.TEST].detail('a'+j['id'][1])
            self.assertEqual(pin(desc['instruction']),j['registration']['instruction'])

    def test_crossed_inputs(self):
        for tag in ('0p','2r'):
            doc = deepcopy(audit.baseline())
            doc['starts'][tag]['packet'] = doc['starts'][tag[0]+('p' if tag[1]=='r' else 'r')]['packet']
            with self.assertRaises(ValueError):
                audit.q.verify(doc,pin(doc))
        doc = deepcopy(audit.baseline())
        doc['distances']['0r'][0] += 1
        with self.assertRaises(ValueError):
            audit.q.verify(doc,pin(doc))

    def test_only_first_frame_switches(self):
        models = {}
        for key,sign in [('ap',-1),('ar',1)]:
            x = np.zeros((280,7),np.float32)
            x[:,6] = -1
            x[80:220,6] = 1
            x[140:,1] = .2*sign
            models[key] = run.roster.base.fit(x)
        frames = [bytes([x])*196608 for x in (1,233)]
        learner = vision.Centers([(frames[0],False),(frames[1],True)]*2)
        words = dict(plate='ap',basket='ar')
        for text in words:
            for layout in (0,1):
                upper = Actor(models,words,learner)
                skill = Actor(models,words)
                for tick in range(0,280,10):
                    state = np.zeros(9,dtype='<f4')
                    state[1] = .01 if tick==150 else 0.
                    state[6] = 1.
                    first = frames[layout if not tick else 1-layout]
                    packet = oc.Packet(text,first,frames[1-layout],state.tobytes())
                    _,delegate,a = upper(packet)
                    _,b = skill(packet)
                    self.assertEqual(a.tobytes()==b.tobytes(),tick<140 or layout==0)
                    self.assertEqual(delegate,not (upper.choice=='ap' and tick>=150))
                self.assertIsNone(skill.front)
                self.assertEqual(skill.choice,words[text])
                self.assertEqual(upper.choice,vision.route(words[text],bool(layout)))
                self.assertEqual(upper.motor.deltas,skill.motor.deltas)
                with self.assertRaises(ValueError):
                    upper(packet._replace(text='other'))

    def test_unscored(self):
        with self.assertRaises(ValueError):
            audit.verify({},pin({}))
        with self.assertRaises(ValueError):
            audit.outcome(None,False)
