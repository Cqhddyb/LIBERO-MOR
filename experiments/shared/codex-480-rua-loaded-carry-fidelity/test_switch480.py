"""Synthetic switch boundaries. A loaded switch need not be a changed command."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_switch_window as sw


def signal(z=50000,both=True,table=False):
    x=[0]*18
    x[2]=z
    x[13]=3 if both else 0
    x[14]=int(table)
    return x


def sample(h=5,index=2,also=False):
    blocks=[dict(writer='direct',applied='abc') for _ in range(280//h)]
    a={'record':{'signals':[signal() for _ in range(280)]},'trace':{'blocks':blocks}}
    b=deepcopy(a)
    b['trace']['blocks'][index-1]['writer']='skill'
    if also:blocks[index-1]['writer']='skill'
    row=dict(group='demo',request='q',role=0,strict=[True,False],first_signal_tick=None,
             first_block_at={k:None for k in ('applied','contacts','state','packet')})
    return row,(a,b),h


def events(item):return sw.align(*item)['events']


class Switch(unittest.TestCase):
    def test_switch_without_change(self):
        e,=events(sample())
        self.assertEqual(e['switches'],[False,True])
        self.assertEqual(e['reason'],'matched_loaded')
        self.assertFalse(e['changed_at_switch_block'])
        self.assertEqual(sw.count([e])['paired_high_loss']['neither'],1)

    def test_pre_action_packet(self):
        for field,at,is_pair in [('packet',10,False),('packet',15,True),('state',5,False),('state',10,True),
                                 ('contacts',5,False),('applied',5,False)]:
            x=sample()
            x[0]['first_block_at'][field]=at
            self.assertEqual(events(x)[0]['same_prefix'],is_pair)
        for t,ok in [(10,False),(11,True)]:
            x=sample()
            x[0]['first_signal_tick']=t
            self.assertEqual(events(x)[0]['same_prefix'],ok)

    def test_no_denominator(self):
        x=sample()
        for side in x[1]:side['record']['signals'][9]=signal(z=0)
        counts=sw.count(events(x))
        self.assertEqual(counts['reasons'],{'empty':1})
        self.assertIsNone(counts['profiles'][0]['high_loss_rate'])
        x[1][0]['trace']['blocks'][2]['writer']='skill'
        self.assertEqual(events(x)[0]['reason'],'not_both_direct')

    def test_delayed_high_loss_not_support(self):
        x=sample(also=True)
        x[1][1]['record']['signals'][13]=signal(both=False)
        x[1][0]['record']['signals'][11]=signal(z=0,both=False,table=True)
        a,b=events(x)[0]['windows']
        self.assertEqual((a['observed_outcome'],b['first_exit_offset']),('supported',4))
        counts=sw.count(events(x))
        self.assertEqual(counts['paired_high_loss']['right_only'],1)
        self.assertEqual(counts['profiles'][1]['delayed'],1)

    def test_censor_both_sides(self):
        x=sample(index=55)
        self.assertEqual(events(x)[0]['windows'][1]['censored'],'end_of_budget')
        x=sample()
        x[1][0]['trace']['blocks'][3]['writer']='skill'
        x[1][1]['record']['signals'][12]=signal(both=False)
        partial=events(x)[0]
        self.assertEqual(partial['windows'][0]['censored'],'redelegated')
        counts=sw.count([partial])
        self.assertEqual((counts['complete'],counts['loss_seen_in_censored_pairs']),(0,1))
        self.assertIsNone(counts['profiles'][1]['high_loss_rate'])


if __name__=='__main__':unittest.main()
