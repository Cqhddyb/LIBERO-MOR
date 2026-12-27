from collections import deque
from types import SimpleNamespace
import unittest

import numpy as np

import language108 as lang
from vla_diag_atlas_faults import CAM, WRIST, POS, QUAT, FINGERS


class MatchedLanguage(unittest.TestCase):
    def test_roster(self):
        rows = lang.locked()['jobs']
        self.assertEqual(len(rows),80)
        self.assertEqual(len({r['key'] for r in rows}),80)
        for part,count in [('development',8),('other_starts',32)]:
            for j in range(2):
                self.assertEqual(len(lang.jobs(part,j)),count)
        for i in (1,0,2,3,4):
            for mode in lang.KINDS[2:]:
                subset = [r for r in rows if r['init']==i and r['mode']==mode]
                for g in {tuple(r['allowed']) for r in subset}:
                    a,b = [r for r in subset if tuple(r['allowed'])==g]
                    self.assertEqual(a['anchor'],b['anchor'])
                    self.assertEqual(a['order'],b['order'][::-1])
                    self.assertNotEqual(a['prompt_sha256'],b['prompt_sha256'])

    def test_actual_wire(self):
        t = lang.trial(lang.jobs('development')[0])
        current = {CAM:np.zeros((256,256,3),np.uint8),WRIST:np.ones((256,256,3),np.uint8),POS:np.zeros(3),
                   QUAT:np.ones(4),FINGERS:np.zeros(2),'instruction':t.prompt}
        sent = []
        def exchange(msg):
            sent.append(msg)
            return dict(chunk=np.zeros((12,7)).tolist(),ms=25.)
        client = lang.LanguageClient(SimpleNamespace(spec=lang.SPEC,queue=deque(),exchange=exchange),t)
        client.predict(current)
        self.assertEqual(client.calls[0]['packet'],lang.sha(sent[0]))
        with self.assertRaises(ValueError):
            client.predict(dict(current,instruction=t.prompt+' other'))
        self.assertEqual(len(sent),1)

    def test_no_hidden_intent(self):
        j = next(r for r in lang.jobs('development') if r['mode']=='ambiguous_target')
        t = lang.trial(j)
        self.assertEqual(t.language.allowed,('ap','bp'))
        for code,state in [([0,0,0,0],'neither'),([1,0,0,0],'neither'),([3,0,0,0],'one_option'),
                           ([0,0,3,0],'one_option'),([3,0,3,0],'both_options')]:
            end = lang.terminal_readout([code]*10,t.language)
            record = dict(endpoint=end,pretrigger=None,process=None,actuation=None)
            self.assertIsNone(lang.score_endpoint(record,t))
            self.assertEqual(end['language']['status'],state)
            with self.assertRaises(ValueError):
                lang.score_endpoint(dict(record,process={'strict':True}),t)

    def test_correction_is_not_first_mention(self):
        t = lang.trial(lang.jobs('development')[0])
        self.assertEqual(t.language.kind,'correct_target')
        end = lang.terminal_readout([[0,0,3,0]]*10,t.language)
        self.assertEqual(end['language']['status'],'competitor_only')
        self.assertFalse(end['language']['determinate_goal_met'])

    def test_input_matching(self):
        a = dict(job={'init':1},calls=[dict(observation='a',packet='b')])
        with self.assertRaises(ValueError):
            lang.paired([a,a])
        with self.assertRaises(ValueError):
            lang.paired([a,dict(a,calls=[dict(observation='c',packet='d')])])

class SetValued(unittest.TestCase):
    def test_order_response(self):
        from card108 import order_response
        pair = ['ap','bp']
        self.assertEqual(order_response(pair,['ap'],['ap']),'same_choice')
        self.assertEqual(order_response(pair,['ap'],['bp']),'first_both')
        self.assertEqual(order_response(pair,['bp'],['ap']),'last_both')
        self.assertEqual(order_response(pair,[],['ap']),'no_unique_pair')
        self.assertEqual(order_response(pair,pair,['ap']),'no_unique_pair')
        with self.assertRaises(ValueError):
            order_response(pair,['br'],['ap'])

    def test_no_unique_is_na(self):
        from card108 import choices
        rows = []
        for j in lang.jobs('development'):
            if j['mode']=='ambiguous_destination':
                t = lang.trial(j)
                rows.append(dict(job=j,actions=np.zeros((280,7)),calls=[dict(observation='ok')],
                            physical=dict(endpoint=lang.terminal_readout([[0]*4]*10,t.language))))
        result = choices(rows)
        self.assertIsNone(result['same']['rate'])
        self.assertEqual(result['compatible']['rate'],0)
        self.assertEqual(result['unique_pairs']['denominator'],2)
        with self.assertRaises(ValueError):
            choices(rows[:-1])

class Receipts(unittest.TestCase):
    def test_all_branches_recount_and_mismatched_prompt(self):
        import card108
        card = card108.recount()
        self.assertEqual(card['new_cpu_replays'],80)
        rows = lang.read(lang.HERE/'development.json.gz')
        rows[1]['calls'][10]['prompt'] = rows[0]['calls'][10]['prompt']
        with self.assertRaises(ValueError):
            card108.validate('development',rows)

    def test_altered_last_window(self):
        rows = lang.read(lang.HERE/'development.json.gz')
        r = rows[0]
        t = lang.trial(r['job'])
        r['physical']['endpoint']['supported']['ap'] = not r['physical']['endpoint']['supported']['ap']
        with self.assertRaises(ValueError):
            lang.score_endpoint(r['physical'],t)
