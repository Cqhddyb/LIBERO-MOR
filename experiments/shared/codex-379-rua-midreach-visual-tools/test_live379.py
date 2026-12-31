"""Synthetic policy and receipt tampering. Does not run a trial or a trained endpoint."""
from copy import deepcopy
from itertools import product
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read379 as a
from read379 import card, wire, ref, task, pin, sha


def cohort(choice,keep,redirect):
    physical = redirect if choice=='redirect' else keep
    return [dict(index=0,role=j,condition=c,tool=choice,claim=False,keep=keep,redirect=redirect,
                 physical=physical,low=physical,aligned=physical,sustained=physical)
            for j in (0,1) for c in card.CONDITIONS]


def receipt():
    # Only the already published 378 pilot; its action, frames and model are never issued.
    d = ref.verify('pilot')['records'][0]
    q = (0,0,'sham')
    left,right = d['arms'][:2]
    controls = {q:dict(keep=left,redirect=right,start=d['screens'][0]['start'])}
    images = left['images']+['e'*64]
    def call(text,frames,value):
        return dict(header=sha(wire.header(text,frames)),response='a'*64,packet='b'*64,input_tokens='c'*64,
                    output_tokens='d'*64,wait_ns=9,ns=8,value=value,length=200,generated=2)
    k = a.key(q)
    m = dict(left['motion'],key=k)
    row = dict(key=k,images=images,ticks=[12,16,280],read_ns=[1]*3,tool=call(a.cue(q),images[:2],'keep'),
               aligned=call(a.cue(q,'keep'),images,True),motion=m,trace=left['trace'],wall_ns=121,rest_ns=100,
               replayed=pin([m,left['trace']]),replay_ns=100,written=m['commands'])
    return q,row,controls


class TestLive(unittest.TestCase):
    def test_all_response_and_feasibility_states(self):
        for tool,keep,redirect in product((None,'keep','redirect'),(True,False),(True,False)):
            table = card.report(cohort(tool,keep,redirect))
            self.assertEqual(table['all']['rescued'],6*int(tool=='redirect' and not keep and redirect))
            self.assertEqual(table['all']['harmed'],6*int(tool=='redirect' and keep and not redirect))
            self.assertEqual(table['all']['strict'],6*int(keep if tool=='keep' else redirect if tool else False))
            self.assertEqual(table['all']['frozen'],table['all']['strict'])
            self.assertEqual(table['all']['claim_vs_last']['missing'],0)

    def test_paired_control_and_missing(self):
        rows = cohort('keep',True,False)
        for r in rows:
            if r['condition']=='target':
                r.update(tool='redirect',keep=False,redirect=True,claim=None)
        total = card.report(rows)
        self.assertEqual(total['all']['gain_vs_frozen'],2)
        self.assertEqual(total['robust']['strict'],dict(triples=2,sixes=1))
        self.assertEqual(total['robust']['frozen'],dict(triples=0,sixes=0))
        self.assertEqual(total['all']['claim_vs_last']['missing'],2)
        for insufficient in ([],rows[:-1],rows[:-1]+rows[:1]):
            with self.assertRaises(ValueError):
                card.report(insufficient)

    def test_reject_altered_command_clock_image_or_claim(self):
        q,row,checks = receipt()
        with patch.object(a,'controls',return_value=checks):
            self.assertTrue(a.check(row,q)['physical'])
            for field,k,v in [('tool','value','redirect'),('aligned','value',1),('images',1,row['images'][0]),
                              ('trace','resume','e'*64),('read_ns',0,2),('ticks',1,15),('tool','ns',99),
                              ('motion','sim_us',999999),('tool','generated',25)]:
                case = deepcopy(row)
                case[field][k] = v
                with self.assertRaises(ValueError):
                    a.check(case,q)
            with self.assertRaises(ValueError):
                a.check(dict(row,replayed=pin([{},{}])),q)
            with self.assertRaises(ValueError):
                a.check(dict(row,written='e'*64),q)

    def test_real_packet_receipt_check(self):
        frames = [bytes(wire.SIZE)]*2
        r = dict(packet=sha(wire.packet('p',frames)),input_tokens='0'*64,length=123,ns=4,
                 text='{"tool":"redirect"}',generated=[3,4],prompt=sha(b'p'),images=list(map(sha,frames)))
        self.assertEqual(a.projection(r,'p',frames,'tool',6)['value'],'redirect')
        with self.assertRaises(ValueError):
            a.projection(dict(r,packet=sha(b'other')),'p',frames,'tool',6)
        self.assertIsNone(a.projection(dict(r,text='invalid'),'p',frames,'tool',6)['value'])

    def test_menu_holds_across_changes(self):
        for i in task.INDICES:
            menus = []
            for j in (0,1):
                prompts = {a.cue((i,j,e)) for e in task.EVENTS}
                self.assertEqual(len(prompts),1)
                p = prompts.pop()
                menus.append(p.index('"keep"')<p.index('"redirect"'))
            self.assertNotEqual(*menus)
        self.assertEqual(a.enroll(a.read(a.HERE/'gate.json')),a.GATE)


if __name__=='__main__':
    unittest.main()
