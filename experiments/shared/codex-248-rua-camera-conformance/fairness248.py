"""Cross-check the two camera reports before displaying either. No policy or renderer."""
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
import counter248 as counter
from counter248 import need, pin, read

PLAN = '371f1468746bedf75c850c6a72d12d06c08725d90e13b0b0aeb89bd15201ac9e'
LEDGERS = {'pilot':'740968f6f05259c7e1b9c08e95c889428664868a9b18aa26a1bc2a76a7f9226b',
           'transfer':'3284f5eb3010da2d61ab709b3e58d0e8a9562c9f2bdb2cf1ee7b8ea007de05d4'}


def checked():
    need(pin(read(counter.PREVIOUS/'plan.json'))==PLAN,'different camera plan')
    panels = []
    for split, ledger in LEDGERS.items():
        # measure audits both physical arms, the original views, timing and the reference card.
        example = counter.measure(split)
        actual = read(counter.PREVIOUS/(split+'-card.json'))
        need(actual['plan']==PLAN and actual['ledger']==example['source']==ledger,
             'different physical routes or receipts')
        need(pin(example)==pin(read(counter.HERE/(split+'.json'))) and example['observed_leak_rate'] is None,
             'different hypothetical routing')
        t = example['totals']
        for arm in actual['totals'].values():
            need(arm['requests']==t['requests'] and arm['returns']==arm['grants'],'incomplete read or hand-back')
        need(t['source_mismatch']==t['extra_visible']+t['missing_visible']+t['same_pixels'],
             'counterexample does not partition misrouted reads')
        panels.append((actual,example))
    return panels


def display(panels):
    for actual,example in panels:
        split = actual['split']
        a,b = (actual['totals'][m] for m in ('separate','fanout'))
        summary = actual['overall']
        print('247 |',split,'| measured route pairs',summary['pairs'],'| matched reads',b['requests'],
              '| captures',a['captures'],'->',b['captures'],'| hand-backs (separate/shared)',a['returns'],b['returns'],
              '| median paired wall reduction',f"{summary['wall_ns']['median_reduction_pct']:.2f}%",
              '| no model calls or task score')
        t = example['totals']
        print('248 |',split,'| hypothetical first-reader cache only | extra/missing/same pixels on wrong role',
              t['extra_visible'],t['missing_visible'],t['same_pixels'],'| not observed leaks')


if __name__=='__main__':
    display(checked())
