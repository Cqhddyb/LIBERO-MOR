"""No model calls. The integration suite compares archived and synthetic answers exactly."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import check277 as ref
import example_worker
from check277 import f,g


class Flow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = g.build()
        cls.doc,cls.card = ref.demo(cls.graph)

    def test_archived_native(self):
        doc,result = ref.native(self.graph)
        self.assertEqual(g.pin(result),'ab08c9a7c8e6226ba1e7786b0a5fe60c5e4fb657b9ed7b0d9a41024613db17bb')
        self.assertEqual(doc['panels'],['native'])

    def test_exact_reuse(self):
        self.assertEqual((self.card['references'],self.card['distinct'],self.card['shared_across_panels']),(800,480,80))
        self.assertEqual(self.card['transfer']['headers']['additional'],128)
        self.assertEqual(self.card['transfer']['dialogue']['additional'],168)
        self.assertEqual(self.card['transfer']['native']['additional'],88)
        self.assertEqual(g.pin(self.card),'069bac31f22ae39398af0c9a1f16f01ba637cc69a87757fdc59af9341cf34759')
        self.assertEqual(len(self.graph['stimuli']),1600)
        self.assertEqual(len({tuple(v['views']) for v in self.graph['stimuli'].values()}),135)

    def test_malformed_submissions(self):
        for defect in ('repeated','missing','foreign','order','panel','metadata','invalid'):
            d = deepcopy(self.doc); a = d['answers']
            if defect=='repeated': a.append(a[0])
            if defect=='missing': a.pop()
            if defect=='foreign': a[0]['question'] = '0'*64
            if defect=='order': a[0],a[1] = a[1],a[0]
            if defect=='panel': d['panels'].reverse()
            if defect=='metadata': a[0]['goal'] = 'hidden'
            if defect=='invalid': a[0]['answer'] = 'ASK'
            with self.subTest(defect=defect),self.assertRaises(ValueError): f.recount(self.graph,d)

    def test_cannot_substitute_physics_or_pixels(self):
        for defect in ('judgment','view','body'):
            d = deepcopy(self.graph); v = next(iter(d['stimuli'].values()))
            if defect=='judgment':
                field = next(iter(d['cases']['dev'][0]['leaves'].values()))
                field[0] = not field[0]
            if defect=='view': v['views'][0] = '1'*64
            if defect=='body': v['text'] += ' changed'
            with self.subTest(defect=defect),self.assertRaises(ValueError): f.validate(d)

    def test_no_invalid_motion_imputation(self):
        for menu in (('PUDDING','CHEESE'),('PLATE','BASKET'),('RETRY','RETRACT'),('DONE','FAILED'),
                     ('PLATE','BASKET','ASK')):
            def answer(k,v):
                return 'INVALID' if tuple(v['menu'])==menu else example_worker.decide(v['text'],None,None)
            card,doc,parts = f.evaluate(self.graph,f.PANELS,answer)
            ref.check(card,parts)
            if menu[0]=='DONE':
                x = card['transfer']['native']['score']
                self.assertEqual(x['all']['strict']['n'],32)
                self.assertEqual(x['declaration']['correct_declaration']['n'],0)
            if menu[0]=='RETRY':
                self.assertIsNone(card['transfer']['native']['score']['all']['given_observed']['rate'])

    def test_packet_has_only_text_and_views(self):
        v = next(iter(self.graph['stimuli'].values()))
        line = f.payload(v['text'],bytes(2*f.SIZE))
        self.assertEqual(set(json.loads(line)),{'text','rgb'})
        k = example_worker.respond(line)['question']
        self.assertNotIn(k,self.graph['stimuli'])
        bad = dict(json.loads(line),choice='hidden')
        with self.assertRaises(ValueError): example_worker.respond(f.encode(bad))


if __name__=='__main__':
    unittest.main()
