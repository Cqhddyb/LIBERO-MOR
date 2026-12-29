"""No physics, no policies and no partial scoring. Fixtures below are synthetic."""
from copy import deepcopy
import gzip
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit252 as a
from audit252 import quality as p


def fake(mode,first,end,continued,contact=0,move=0.,again=False):
    grips = [70,150] if again else [70]
    gap = None if first is None else (not end or continued is False)
    t = dict(strict=end,strict_first=first,strict20=continued,followed=continued is not None,
             any_later_strict_loss=gap,endpoint_strict_loss=None if first is None else not end,
             horizon=280,goal_maintained=end,grasp_first=70,touch_first=66,other_run3=contact>=3,
             other_steps=contact,other_total3=contact>=3,relaxed=end,terminal_contact_steps={},terminal_disallowed=[])
    low = contact<=2 and move<=10
    tol = low and end
    q = dict(tolerant=tol,first_pass=tol and not contact and not again,with_regrasp=tol and again,
             with_light_contact=tol and contact>0)
    body = dict(contact_ticks=contact,max_mm=move,max_deg=0.,within_limits=move<=10)
    side = dict(by_body={'other':body},contact_ticks=contact,minimal_effect=low)
    proc = dict(protocol='atlas-process-v1',terminal=t,stable_grips={'cup':grips},close_segments=[65],
                extra_close=False,regrasp=again,quality=q,collateral=side,targets_released=True)
    pristine = mode=='f32'
    w = None if pristine else dict(first=121,first_wire=121,signed_zero=0,changed_ticks=1,changed_values=2,
                                    max_abs=.002,squared=.000005)
    c = dict(first_state=None if pristine else 122,different_states=0 if pristine else 159,different_end=not pristine)
    return dict(physical={'process':proc},wire=w,change=c)


def triple():
    return dict(f32=fake('f32',230,True,True),q127=fake('q127',269,True,None,1,3,True),
                q7=fake('q7',None,False,None))


class Score(unittest.TestCase):
    def test_same_total_but_exchanged(self):
        x,y = triple(),triple()
        y['f32'] = fake('f32',220,False,True)
        y['q7'] = fake('q7',240,True,True)
        info = p.panel([x,y])
        self.assertEqual(info['vs_original']['q7']['paired']['strict'],
                         dict(n=2,both=0,left_only=1,right_only=1,neither=0))
        self.assertEqual(info['by_mode']['f32']['lost_after_pass'],dict(yes=1,n=2,rate=.5))
        self.assertEqual(info['vs_original']['q7']['strict20']['both'],1)
        self.assertEqual(info['vs_original']['q7']['wire']['values'],1920)

    def test_missing_follow_up_never_becomes_failure(self):
        doc = p.panel([triple()])
        self.assertIsNone(doc['by_mode']['q7']['lost_by_end']['rate'])
        self.assertEqual(doc['by_mode']['q127']['opportunities']['late'],1)
        self.assertIsNone(doc['by_mode']['q127']['passed_given_observed']['rate'])
        self.assertIsNone(doc['vs_original']['q127']['strict20'])
        self.assertEqual(doc['by_mode']['q127']['counts']['with_regrasp'],1)
        self.assertEqual(doc['by_mode']['q127']['counts']['with_light_contact'],1)
        self.assertEqual(doc['by_mode']['q127']['counts']['first_pass'],0)

    def test_contact_and_displacement(self):
        x = triple()
        x['q127'] = fake('q127',221,True,True,1,10.1)
        x['q7'] = fake('q7',221,True,True,3,2.)
        result = p.panel([x])['by_mode']
        self.assertEqual(result['q127']['counts']['strict'],1)
        self.assertEqual(result['q127']['counts']['tolerant'],0)
        self.assertEqual(result['q127']['counts']['other_run3'],0)
        self.assertEqual(result['q7']['counts']['other_run3'],1)
        self.assertEqual(result['q7']['counts']['bystander_moved'],0)

    def test_signed_zero_is_not_motion(self):
        x = triple()
        x['q7']['wire'] = dict(first=None,first_wire=140,signed_zero=1,changed_ticks=0,changed_values=0,
                            max_abs=0.,squared=0.)
        x['q7']['change'] = dict(x['f32']['change'])
        x['q7']['physical'] = deepcopy(x['f32']['physical'])
        self.assertEqual(p.panel([x])['vs_original']['q7']['wire']['first_numeric'],{'none':1})
        x['q7']['change'] = dict(x['q127']['change'])
        with self.assertRaises(ValueError):
            p.panel([x])

    def test_invalid_summary(self):
        for group,field,bad in [('wire','first',120),('wire','max_abs',.02),('wire','squared',float('nan')),
                                ('wire','changed_values',7),('change','different_states',160),
                                ('change','different_states',False),('change','first_state',120)]:
            x = triple()
            x['q127'][group][field] = bad
            with self.assertRaises(ValueError):
                p.panel([x])
        x = triple()
        del x['f32']
        with self.assertRaises(ValueError):
            p.panel([x])

    def test_invalid_process(self):
        for field,bad in [('followed',True),('touch_first',70),('strict20',False),('strict_first',0),
                          ('other_steps',10),('relaxed',False)]:
            x = triple()
            x['q127']['physical']['process']['terminal'][field] = bad
            with self.assertRaises(ValueError):
                p.panel([x])

    def test_partition(self):
        items = [k for phase in a.PARTS for k in a.indices(phase)]
        self.assertEqual(len(items),378)
        self.assertEqual(set(items),{(i,m) for i in range(126) for m in a.MODES})
        self.assertEqual([len(a.indices(k)) for k in a.PARTS],[2,4,66,66,60,60,60,60])

    def test_admission_only(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for phase in ('control','pilot'):
                f = phase+'.json.gz'
                (root/f).write_bytes((a.HERE/f).read_bytes())
            self.assertEqual(a.coverage(root,[])['missing_quantized'],248)
            self.assertIsNone(a.coverage(root,[])['score'])
            with self.assertRaises(ValueError):
                a.coverage(root,['f'*64])
            records = json.loads(gzip.decompress((root/'pilot.json.gz').read_bytes()))
            for key in ['prefix','replay']:
                item = deepcopy(records[0])
                item[key] = '0'*64
                with self.assertRaises(ValueError):
                    a.verify(a.roster()[0],'q127',item)
            with self.assertRaises(ValueError):
                a.verify(a.roster()[1],'q127',records[0])
            (root/'shard1.json.gz').write_bytes(b'')
            with self.assertRaises(ValueError):
                a.coverage(root,['f'*64])


if __name__=='__main__':
    unittest.main()
