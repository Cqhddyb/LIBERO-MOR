"""Synthetic transport around public calibration signals. No policy is started."""
from pathlib import Path
import copy
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua as cli
from vla_diag_rua import carry, digest, read, source
import vla_diag_rua_carry_runtime as runtime

H = 'e'*64


def fabricated_job(s, job, rows):
    # Artificial timings, hashes and writers to exercise the verifier, never published as measurements.
    base = cli.lift.view.project(s['screen'])
    first = cli.lift.view.explain(job['key'],base,base,'returned',{k:base['fields'][k] for k in ('front','wrist')})
    blocks,extra,grants = [],[],[]
    for t in range(0,280,10):
        skill = t in (140,270)
        if skill:
            grants.append(dict(start=t,end=t+10,limit=t+10,reason='completed',returned=True,
                               remaining=270-t,physical_can_act=t<270))
        blocks.append(dict(at=t,packet=H,upper_ns=1,skill_ns=int(skill),writer='skill' if skill else 'direct',
                           selected=H,applied=H))
        extra.append(dict(applied=H,axes=H,grip=H,state=H,contacts=H))
    row = dict(binding=job,signals=rows,sim_us=14000000,wait_ns=30,wall_ns=100)
    trace = dict(blocks=blocks,grants=grants,camera=dict(captures=56,requests=60,hits=4,ns=50),
                 commands=H,raw=H,states=H,screen=job['screen'],replay_ns=1000)
    trace['replayed'] = digest(cli.pairs.motion(s,row,trace))
    return dict(first=first,record=row,trace=trace,blocks=extra,attested=digest([trace['replayed'],extra]))


class Entry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        studies = carry.reports.results(['pilot'])
        cls.cat = carry.inventory(studies)
        cls.s = cls.cat['starts'][0]
        cls.doc = carry.ref.ref.read(carry.QUAL/'pilot.json.gz')['groups'][0]
        cls.plan = carry.freeze(cls.cat,[cls.s['id']],H,H,H,10)
        cls.pin = digest(cls.plan)
        cls.ev = dict(plan=cls.pin,units=[fabricated_job(cls.s,job,u['motion']['signals'])
                                        for job,u in zip(cls.plan['jobs'],cls.doc['units'][:4],strict=True)])

    def verify(self, ev):
        return carry.verify(self.cat,self.plan,self.pin,ev,digest(ev))

    def test_continuous_authority(self):
        result = self.verify(self.ev)
        c = result['card']
        self.assertEqual((c['all_four'],c['next_direct'],c['loaded_takeovers'],c['returned']),(1,4,4,8))
        self.assertEqual(result['transport']['hits'],16)
        self.assertFalse(result['certified'])
        self.assertEqual(cli.panel_for(self.plan,self.pin),'carry')
        with patch.object(cli,'catalog',return_value=self.cat):
            report = cli.score(self.plan,self.pin,self.ev,digest(self.ev))
        self.assertEqual(report['report_sha256'],digest(result))
        self.assertIn('Loaded takeovers: 4',cli.text_card(dict(report,example=False)))

    def test_nominal_controls(self):
        for u in self.doc['units'][4:]:
            for j in range(4):
                grade = carry.judge(u['motion']['signals'],j,self.s['screen']['start']['line_um'])
                self.assertTrue(grade['nominal20'])
                self.assertFalse(grade['tolerant'])
                self.assertIsNone(grade['completed'])

    def test_which_instruction(self):
        ev = copy.deepcopy(self.ev)
        for n,k in enumerate((1,3,1,3)):
            ev['units'][n] = fabricated_job(self.s,self.plan['jobs'][n],self.doc['units'][k]['motion']['signals'])
        c = self.verify(ev)['card']
        self.assertEqual(c['wrong_instruction'],{'direction':1,'object':1,'both':1})
        self.assertEqual((c['all_four'],c['episodes']['strict'],c['episodes']['nominal_but_not_strict']),(0,1,3))

    def test_transport_tampering(self):
        for channel in ('wall','tape','first','switch','clock','cache','replay','bound','last'):
            ev = copy.deepcopy(self.ev)
            u = ev['units'][0]
            if channel=='wall': u['record']['wall_ns'] = 120000000000
            if channel=='tape': u['blocks'][-1]['grip'] = 'f'*64
            if channel=='first': u['first']['payload']['front'] = H
            if channel=='switch': u['trace']['grants'][0]['returned'] = False
            if channel=='clock': u['record']['wait_ns'] = 1
            if channel=='cache': u['trace']['camera']['hits'] += 1
            if channel=='replay': u['trace']['replayed'] = H
            if channel=='bound': u['record']['binding'] = self.plan['jobs'][1]
            if channel=='last': ev['units'].pop()
            with self.assertRaises(ValueError,msg=channel):
                self.verify(ev)

    def test_one_actor_key(self):
        jobs = carry.freeze(self.cat,None,H,H,H,10)['jobs']
        self.assertEqual(self.plan['jobs'],jobs[:4])
        for invalid in (['475-01','475-01'],['438-01'],[]):
            with self.assertRaises(ValueError):
                carry.freeze(self.cat,invalid,H,H,H,10)
        with self.assertRaises(ValueError):
            carry.freeze(self.cat,None,H,H,H,9)
        with self.assertRaises(ValueError):
            cli.panel_for(self.plan,H)
        with self.assertRaises(ValueError):
            cli.catalog('carry','pairs.zip')

    def test_export_once(self):
        with TemporaryDirectory() as path:
            out = Path(path)/'carry'
            meta = carry.export(self.cat,self.s['id'],out)
            self.assertEqual(meta['requests'],self.s['requests'])
            self.assertEqual(read(out/'evaluator.json')['group'],self.s)
            for n,k in enumerate(self.s['bddl']):
                self.assertEqual(source(out/f'{n}.bddl'),k)
            with self.assertRaises(FileExistsError):
                carry.export(self.cat,self.s['id'],out)

    def test_dispatch_is_mocked(self):
        agent = Path(__file__).resolve()
        p = carry.freeze(self.cat,['475-01'],source(agent),None,H,10)
        with patch.object(cli,'catalog',return_value=self.cat), patch.object(runtime,'dispatch',autospec=True) as stub:
            cli.execute(p,digest(p),agent,None,agent.parent)
            stub.assert_called_once_with(self.cat,p,digest(p),agent.parent,agent,None,None)


if __name__ == '__main__':
    unittest.main()
