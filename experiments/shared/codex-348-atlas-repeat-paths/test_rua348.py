"""Control and physical contact boundaries. No simulator or policy calls."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import rua348 as source
import audit_rua348 as independent
from rua348 import pin, read, encode, timing as c


def artificial():
    return dict(commands=list('a'*280),writers=['skill']*280,states=list(range(280)),
                events=dict(goal='0'*280,closing='0'*280,contact={'target':'7'*280}),
                judge=dict(strict=False,relaxed=False,tolerant=False),physical='same',mask='7'*280,
                signals=dict(target=[True]*280,target_bilateral=[True]*280,bystander=[False]*280))


def stamp(cut, writer):
    return dict(shared_command_prefix=280 if cut is None else cut,
                first_writer_difference=writer,first_command_difference=cut)


class Boundary(unittest.TestCase):
    def test_precommand_is_not_postcommand(self):
        self.assertEqual(c.at_cut('')['mode'],'not_sampled')
        self.assertEqual(c.at_cut('777000'),dict(mode='no_current_contact',gap_since_robot=3,
                                               previous_bilateral_three=True))
        self.assertIsNone(c.at_cut('000')['gap_since_robot'])
        self.assertEqual(c.at_cut('0777')['mode'],'bilateral_three')
        self.assertEqual(c.at_cut('0677')['mode'],'other_finger')
        self.assertEqual(c.at_cut('7774')['mode'],'robot_only')

    def test_third_tick_is_not_run_of_three(self):
        s = [True,False,True,False,True,True,True]
        self.assertEqual(c.steps(s)[2],5)
        self.assertEqual(c.after_three(s),7)
        self.assertIsNone(c.after_three(s[:6]))

    def test_multiple_bodies_count_once(self):
        e = dict(goal='0'*280,closing='1'*280,contact={'a':'0'*280,'r':'4'*280,
                 'x':'475'+'0'*277,'y':'044'+'0'*277})
        v = c.expose(e,('a','r',{'x','y'}))
        self.assertEqual(c.steps(v['bystander']),[1,2,3])
        self.assertEqual(c.steps(v['bystander_fingers']),[2,3])
        self.assertEqual(sum(v['receiver']),280)
        for wrong in ('1'*280, '0'*279, '0'*281):
            e['contact']['x'] = wrong
            with self.assertRaises(ValueError):
                c.expose(e,('a','r',{'x','y'}))

    def test_writer_change_without_command(self):
        a,b = artificial(),artificial()
        b['writers'][10:] = ['direct']*270
        pair = c.contrast(a,b,stamp(None,10))
        self.assertIsNone(pair['split'])
        self.assertIsNone(pair['command'])
        b['physical'] = 'drift'
        with self.assertRaises(ValueError):
            c.contrast(a,b,stamp(None,10))

    def test_switch_in_middle_of_chunk_and_exhaustion(self):
        for used in (2,3):
            a,b = artificial(),artificial()
            for x in (a,b):
                x['signals']['bystander'][:used] = [True]*used
                x['signals']['bystander'][14] = True
            b['commands'][14] = 'b'
            b['writers'][10:] = ['direct']*270
            b['states'][14] += 1
            v = c.contrast(a,b,stamp(14,10))['split']
            self.assertEqual(v['already_over_two'],used==3)
            self.assertEqual(v['prior_bystander_ticks'],used)
            self.assertEqual(v['left']['bystander_ticks'],1)
            self.assertEqual(v['right']['first_suffix_bilateral_three'],17)
            b['states'][13] += 1
            with self.assertRaises(ValueError):
                c.contrast(a,b,stamp(14,10))

    def test_first_and_last_tick_are_valid(self):
        for i in (0,279):
            a,b = artificial(),artificial()
            b['commands'][i] = 'b'
            b['writers'] = ['direct']*280
            v = c.contrast(a,b,stamp(i,0))['split']
            self.assertEqual(v['left']['target_ticks'],280-i)
            self.assertEqual(v['before']['mode'],'not_sampled' if i==0 else 'bilateral_three')

    def test_event_conflict_on_equal_states_fails(self):
        a,b = artificial(),artificial()
        b['events']['contact']['target'] = '0'+'7'*279
        with self.assertRaisesRegex(ValueError,'event or state'):
            c.contrast(a,b,stamp(None,None))


class RealArchive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.card = read(source.HERE/'rua-contact.json')
        cls.plan,cls.tape = source.sources()['hold2']['2r']

    def test_archive_and_arithmetic(self):
        self.assertEqual(encode(source.rebuild()),encode(self.card))
        independent.check(self.card)

    def test_original_pins(self):
        with self.assertRaises(ValueError):
            c.score(self.plan,pin(self.plan),self.tape,'0'*64)
        with self.assertRaises(ValueError):
            c.score(self.plan,'0'*64,self.tape,pin(self.tape))

    def test_wrong_request_or_origin(self):
        for bad in (dict(self.plan,scene='foreign'), dict(self.plan,layout=1), dict(self.plan,goal='ap'),
                    dict(self.plan,bddl='1'*64), dict(self.plan,start='0'*64)):
            with self.assertRaises(ValueError):
                c.score(bad,pin(bad),self.tape,pin(self.tape))

    def test_missing_or_mixed_permission(self):
        for rows in (self.tape[:3],self.tape[::-1],self.tape[:3]+self.tape[:1],
                     self.tape[:3]+source.sources()['339']['2r'][-1][3:]):
            with self.assertRaises(ValueError):
                c.score(self.plan,pin(self.plan),rows,pin(rows))

    def test_changed_packet_and_return(self):
        for part in ('packet','grant'):
            rows = deepcopy(self.tape)
            if part=='packet':
                rows[0]['wire']['rows'][0]['packet'] = 'f'*64
            else:
                next(x['wire'] for x in rows if x['wire']['arm']=='fixed')['grants'].pop()
            with self.assertRaises(ValueError):
                c.score(self.plan,pin(self.plan),rows,pin(rows))

    def test_changed_goal_or_motion_even_if_signed_again(self):
        for field in ('goal','cost','trace'):
            rows = deepcopy(self.tape)
            online = rows[0]['online']
            if field=='goal':
                s = rows[0]['events']['goal']
                rows[0]['events']['goal'] = s[:-10]+('0'*10 if s.endswith('1'*10) else '1'*10)
            elif field=='cost':
                online['physical']['process']['collateral']['contact_ticks'] += 1
            else:
                online['state_trace'][0] = '0'*64
            rows[0]['replay'] = pin(online)
            with self.assertRaises(ValueError):
                c.score(self.plan,pin(self.plan),rows,pin(rows))

    def test_no_claim_on_misplaced_evidence(self):
        changed = deepcopy(self.card)
        changed['conditions']['338']['quartets']['0p']['arms']['direct']['third_writer'] = 'other'
        with self.assertRaises(ValueError):
            independent.check(changed)


if __name__=='__main__':
    unittest.main()
