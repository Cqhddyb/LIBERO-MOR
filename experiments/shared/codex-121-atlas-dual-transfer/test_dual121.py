import copy
import unittest

import gate121 as g
from vla_diag_atlas_dual import ATOMS, GOALS, audit_progress, paired_card, terminal_readout


def synthetic(codes,goal='ap-br'):
    n = len(codes['ap'])
    last = [[int(codes[a][i])&3 for a in ATOMS] for i in range(-10,0)]
    endpoint = terminal_readout(last,None)
    hits = [all(int(codes[a][i])&1 for a in goal.split('-')) for i in range(n)]
    term = dict(strict=False,goal_first=next((i for i,ok in enumerate(hits,1) if ok),None),goal_maintained=all(hits[-10:]))
    return dict(dual=dict(prefix12='a'*64,atoms=codes),endpoint=endpoint,
                process=dict(terminal=term),commands_sha256='b'*64)


def codes(a='0'*20,b='0'*20):
    return dict(ap=a,ar=''.join(str(int(x)&4) for x in a),br=b,bp=''.join(str(int(x)&4) for x in b))


class DualProgress(unittest.TestCase):
    def test_distinguish_conjunction_from_separate(self):
        r = audit_progress(synthetic(codes('3'*10+'0'*10,'0'*10+'3'*10)),GOALS[0],20)
        self.assertTrue(r['both_local'] and r['separate_only'])
        self.assertFalse(r['joint_local'])
        self.assertEqual(r['first'],dict(ap=10,ar=None,bp=None,br=20))
        self.assertEqual(r['final_local'],1)
        r = audit_progress(synthetic(codes('3'*20,'0'*10+'3'*10)),GOALS[0],20)
        self.assertEqual(r['first_joint'],20)
        self.assertFalse(r['separate_only'])

    def test_contact_and_predicate_are_distinct(self):
        r = audit_progress(synthetic(codes('1'*20,'7'*20)),GOALS[0],20)
        self.assertEqual((r['final_predicates'],r['final_supported'],r['final_local']),(2,1,0))
        self.assertFalse(r['any_local'])
        r = audit_progress(synthetic(codes('0'*11+'3'*9,'3'*20)),GOALS[0],20)
        self.assertEqual(r['first']['ap'],None)
        self.assertEqual(r['final_local'],1)

    def test_invalid_physical_evidence(self):
        p = synthetic(codes('3'*20,'7'*20))
        for case in ('short','digit','endpoint','finger','first','strict'):
            bad = copy.deepcopy(p)
            if case=='short':
                bad['dual']['atoms']['ap'] = '3'*19
            if case=='digit':
                bad['dual']['atoms']['ap'] = '8'*20
            if case=='finger':
                bad['dual']['atoms']['bp'] = '0'*20
            if case=='endpoint':
                bad['endpoint']['supported']['ap'] = False
            if case=='first':
                bad['process']['terminal']['goal_first'] = 12
            if case=='strict':
                bad['process']['terminal']['strict'] = True
            with self.subTest(case=case),self.assertRaises(ValueError):
                audit_progress(bad,GOALS[0],20)

    def test_opposite_mapping_and_missing_arm(self):
        c = codes('3'*20,'3'*20)
        roster = {k:dict(goal=k,scene_id='s',init=0,handover='same') for k in GOALS}
        rows = {k:synthetic(c,k) for k in GOALS}
        r = paired_card(roster,rows,20)
        self.assertEqual(r['episodes']['reversed_supported']['n'],1)
        self.assertEqual(r['pairs']['same_commands']['n'],1)
        self.assertEqual(r['components']['lost']['d'],2)
        self.assertIsNone(r['by_atom']['bp']['lost']['rate'])
        roster[GOALS[0]]['handover'] = 'different'
        with self.assertRaises(ValueError):
            paired_card(roster,rows,20)

    def test_full_card_and_one_missing(self):
        metric = g.base.breadth
        plan = g.locked()
        ident = plan['identity']
        items,entries = [],[]
        n = 560
        for j in plan['jobs'][:2]:
            m = metric.item(j['scene'],j['init'],j['goal'],'c'*64)
            items.append(m)
            p = synthetic(codes('0'*n,'0'*n),j['goal'])
            p.update(actuation=None,states_sha256='a'*64,end='d'*64)
            p['process']['terminal'].update(horizon=n,relaxed=False,other_run3=False,followed=False,strict20=None,
                                            strict_first=None,endpoint_strict_loss=None)
            p['process'].update(protocol=metric.PROCESS,extra_close=False,regrasp=False,
                    quality=dict(tolerant=False,first_pass=False,with_light_contact=False,with_extra_close=False,with_regrasp=False))
            span = dict(ticks=n,wall_s=40.,sim_s=28.,blocked_s=10.,wall_minus_sim_s=12.)
            row = dict(key=j['key'],goal=j['goal'],condition='clean',effect=None,physical=p,
                       replay=metric.digest(p),online=dict(clock=dict(full=span,first_strict=None)))
            entries.append(dict(request_id=m['request_id'],handover=m['handover'],result=row))
        plan = dict(schema=metric.VERSION,layer='synthetic',budget=n,items=items)
        pin = metric.digest(plan)
        for count in (1,2):
            report = metric.score(plan,pin,dict(plan_sha256=pin,identity=ident,rows=entries[:count]),
                                   revision_identity_sha256=g.base.IDENTITY)
            if count==1:
                self.assertIsNone(report['scores'])
            else:
                self.assertEqual(report['scores']['dual']['pairs']['both_strict']['d'],1)
                self.assertIsNone(report['scores']['dual']['components']['lost']['rate'])
