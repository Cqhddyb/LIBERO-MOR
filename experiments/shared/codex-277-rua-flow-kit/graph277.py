"""Export immutable evaluator fixtures from the verified project readers, never sensor bytes."""
from itertools import product
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-276-rua-handback-header')]
import benchmark276 as header
from benchmark276 import m, tree, policy, need
from exam276 import e, old, pin, encode


def build():
    bank = old.bank()
    stimuli = {}
    def register(question,actions):
        key,text,rgb = question
        need(tree.question_id(text,rgb)==key and tree.pixel_id(rgb) in bank.pixels,'unbound pixels')
        v = dict(text=text,views=rgb,menu=list(actions))
        need(stimuli.setdefault(key,v)==v,'one input with different menus')
        return key

    def export(case,by_mode):
        pickup = e.picks()[bank.question(case,[])[0]]
        native,dialogue,headers,leaves,returns = {},{},{},{},{}
        for n in range(4):
            for path in product(*tree.wire.OPTIONS[:n]):
                h = list(path)
                name = '/'.join(path)
                native[name] = register(bank.question(case,h),tree.wire.OPTIONS[n])
                if n==2:
                    pre = bank.pre_release[tree.node(case,h),case.goal]
                    eligible = (tree.route(h)==case.goal and ((not pre['held']) if not case.fault else
                                (pre['target_mask']==3 and pre['changed']==list(range(221,241)))))
                    returns[name] = [pre['prefix'],eligible]
                if n==3:
                    v = tree.evidence.physical(bank.ends[tree.node(case,h)],case.goal)
                    p = v['process']; t = p['terminal']
                    leaves[name] = [t['strict'],p['quality']['tolerant'],t['strict20']]
                if n>0 and path[0]==pickup:
                    for clear,resolved in product((False,True),repeat=2):
                        stage,*q = policy.message(bank,case,h,clear,resolved)
                        key = f'{int(clear)}{int(resolved)}/'+name
                        dialogue[key] = register(q,policy.MENU[stage])
        for mode in m.MODES:
            r = by_mode[case.key,mode]
            need(r['hist'][0]==pickup and r['hist'][1]==policy.destination(case),'wrong fixed inputs')
            headers[mode] = {}
            for arm in m.ARMS:
                text = r['text'] if arm=='current' else m.edit(r['text'],arm)
                k = tree.question_id(text,r['rgb'])
                headers[mode][arm] = register((k,text,r['rgb']),tree.wire.OPTIONS[2])
            shared = ('10/' if mode=='clear' else '01/')+'/'.join(r['hist'])
            need(headers[mode]['current']==dialogue[shared],'lost a shared question')
        return dict(key=case.key,layout=case.init,switch=case.switch,blocked=case.fault,
                    target=tree.wire.OPTIONS[0][case.item],destination=policy.destination(case),pickup=pickup,
                    native=native,dialogue=dialogue,headers=headers,leaves=leaves,returns=returns)
    cases = {}
    for s in header.SPLITS:
        by_mode = {(r['case'].key,r['mode']):r for r in m.trials(s)}
        cases[s] = [export(c,by_mode) for c in policy.cases(s)]
    need(len({tuple(r['views']) for r in stimuli.values()})==135,'missing view')
    return dict(schema='rua-flow-v1',panels=[bank.pin,e.locked(),m.locked()],cases=cases,stimuli=stimuli)


if __name__=='__main__':
    d = build()
    print('Fixture',pin(d),'inputs',len(d['stimuli']),'uncompressed',len(encode(d)))
