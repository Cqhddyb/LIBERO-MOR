"""No archive, GPU, simulator, package install or network is necessary for these checks."""
import copy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_return_custom as panel
from vla_diag_rua_return_custom import api

TOY = 'd7eb13065562d42889aae0f05010f57a85ad78ac76e6ca695767fffdb296fb21'


class OwnReturns(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.folder = self.root/'panel'
        panel.demo(self.folder)
        self.doc = panel.read(self.folder/'pairs.json')
        self.p,self.n = self.doc['pairs'][0]

    def test_external_worker_and_constant(self):
        data = panel.prepare(self.folder,TOY)
        pin,pairs,questions,pixels,_ = data
        self.assertEqual(pin,TOY)
        self.assertEqual(len(questions),6)
        self.assertTrue(all(set(v)=={'text','rgb'} for v in questions.values()))
        for exe,passed in [(HERE/'colour193.py',1),(HERE.parent/'codex-192-rua-learned-return-check/example192.py',0)]:
            out = self.root/exe.stem
            rows = api.dispatch(questions,sorted(questions),pixels,out,[sys.executable,'-I','-S','-u',str(exe)])
            self.assertFalse((out/'pending.json').exists())
            self.assertEqual(len(list(out.glob('*.sent'))),6)
            self.assertEqual(rows,panel.read(out/'answers.json'))
            result = panel.score(data,rows)
            self.assertEqual(result,panel.score(data,rows[::-1]))
            self.assertEqual(result['all']['correct_both_orders'],passed)
            self.assertEqual(result['new_robot_trials'],0)
            self.assertRaises(FileExistsError,api.dispatch,questions,sorted(questions),pixels,out,[])

    def test_missing_or_mutated_image(self):
        f = self.folder/(self.p['rgb'][0]+'.rgb')
        f.write_bytes(bytes(api.SIZE))
        self.assertRaises(ValueError,panel.prepare,self.folder,TOY)
        f.unlink()
        self.assertRaises(FileNotFoundError,panel.prepare,self.folder,TOY)

    def test_frozen_transaction(self):
        self.p['motion'] = 'a'*64
        (self.folder/'pairs.json').write_bytes(panel.encode(self.doc))
        self.assertRaises(ValueError,panel.prepare,self.folder,TOY)
        (self.folder/'pairs.json').write_text('{"schema":1,"schema":2}',encoding='utf-8')
        self.assertRaises(ValueError,panel.prepare,self.folder)

    def test_reject_inconsistent_or_ambiguous_evidence(self):
        for change in [dict(strict_first=None),dict(strict_first=101),dict(strict_first=True),dict(window='1'*10),
                       dict(window='3033333333'),dict(contact_ticks=True),dict(target_released=False),
                       dict(target_released=1),dict(rgb=['../outside','a'*64]),dict(horizon=9),
                       dict(rgb=[self.p['rgb'][0],panel.GRAY_PIN]),dict(answer='ACCEPT')]:
            with self.subTest(fields=list(change)),self.assertRaises(ValueError):
                panel.classify(dict(self.p,**change))
        self.assertRaisesRegex(ValueError,'overlap',panel.classify,dict(self.n,strict_first=98))
        self.assertRaisesRegex(ValueError,'overlap',panel.classify,dict(self.p,strict_first=99,contact_ticks=2))
        self.assertEqual(panel.classify(dict(self.p,strict_first=99)),'positive')
        self.assertRaises(ValueError,panel.classify,dict(self.n,strict_first=25))
        self.assertEqual(panel.classify(dict(self.n,contact_ticks=4,target_released=False)),'negative')

    def test_reject_crossed_start_duplicate_and_copies(self):
        for field in ['handover','horizon','motion','instruction']:
            other = dict(self.n)
            other[field] = dict(handover='0'*64,horizon=400,motion=self.p['motion'],instruction='other')[field]
            self.assertRaises(ValueError,panel.validate,dict(self.doc,pairs=[[self.p,other]]))
        self.assertRaises(ValueError,panel.validate,dict(self.doc,pairs=[[self.p,dict(self.p,motion='c'*64)]]))
        new = copy.deepcopy(self.doc['pairs'][0])
        for row,k in zip(new,'bc'):
            row['motion'] = k*64
        self.doc['pairs'].append(new)
        self.assertRaisesRegex(ValueError,'physical request',panel.validate,self.doc)
        for row in new:
            row['handover'] = 'a'*64
        self.assertRaisesRegex(ValueError,'visible return',panel.validate,self.doc)

    def test_missing_invalid_and_duplicated_responses_are_different(self):
        prepared = panel.prepare(self.folder,TOY)
        rows = [dict(question=k,packet=h,answer='INVALID',wait_ns=1) for k,h in prepared[-1].items()]
        self.assertEqual(panel.score(prepared,rows)['unique_invalid'],6)
        for attempt in [rows[1:],rows+[rows[0]],rows[:1]+rows[:-1]]:
            self.assertRaises(ValueError,panel.score,prepared,attempt)
        for change in (dict(question='0'*64),dict(packet='a'*64),dict(wait_ns=True),dict(answer='YES')):
            self.assertRaises(ValueError,panel.score,prepared,[dict(rows[0],**change),*rows[1:]])

    def test_wrong_worker_does_not_resolve_question(self):
        _,_,qs,pixels,_ = panel.prepare(self.folder,TOY)
        out = self.root/'bad'
        argv = [sys.executable,'-I','-S','-u','-c',"import sys;sys.stdin.buffer.readline();print('{}')"]
        self.assertRaises(ValueError,api.dispatch,qs,sorted(qs),pixels,out,argv)
        self.assertEqual(panel.read(out/'pending.json')['question'],sorted(qs)[0])
        self.assertFalse((out/'answers.json').exists())
