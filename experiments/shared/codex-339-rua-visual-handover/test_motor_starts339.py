"""No simulator; qualification must not depend on the predicted direction."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import motor_starts339 as starts
from motor_starts339 import gate, pin, HERE, load, read, motor


class MotorInput(unittest.TestCase):
    def test_original_training_gate(self):
        data = load(HERE/'motor-gate-physical.json.gz')
        q = gate.verify(data,starts.GATE)
        self.assertEqual(pin(q),starts.CARD)
        self.assertEqual(q,read(HERE/'motor-gate-card.json'))
        self.assertTrue(q['eligible'])
        for key in ('choice','replay','order','contact','missing'):
            altered = deepcopy(data)
            r = altered['trials'][0]
            if key=='choice': r['choice']['distances'][0]+=1
            if key=='replay': r['replay']=pin('wrong')
            if key=='order': altered['trials'].reverse()
            if key=='contact': r['events']['contact'].popitem()
            if key=='missing': altered['trials'].pop()
            with self.subTest(key=key),self.assertRaises(ValueError):
                gate.verify(altered,pin(altered))

    def test_synthetic_no_selection_on_prediction(self):
        doc = dict(plan=pin(starts.plan()),starts={},distances={})
        for t in starts.ORDER:
            state = motor.design()['requests'][t]['state']
            view = {k:dict(rgb=pin([t[:3],k]),std=20.) for k in gate.reset.VIEWS}
            doc['starts'][t]=dict(reset=state,packet=pin(t),captures=[view,deepcopy(view)],end_after=state['end'])
            doc['distances'][t] = [3,0] if t[2]=='0' else [0,3]
        self.assertEqual(starts.verify(doc,pin(doc))['correct'],0)
        for key in ('image','words','source','partial','distance'):
            d = deepcopy(doc)
            a,b = d['starts']['130p'],d['starts']['130r']
            if key=='image': a['captures']=d['starts']['230p']['captures']
            if key=='words': b['packet']=a['packet']
            if key=='source': b['reset']['trace']=pin('bad')
            if key=='partial': d['starts'].popitem()
            if key=='distance': d['distances']['130p']=[1,2]
            with self.subTest(key=key),self.assertRaises(ValueError):
                starts.verify(d,pin(d))
