"""How often would a stale delivery be invisible to an answer-only check? No live queries."""
from collections import Counter
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from frames286 import HERE,t,frames,pin,dump,require,plans

SEALS = {'dev':'6756c4f8b1ede508add9720b41d61d05d724e98287cd8b635823c7de08a91e81',
         'transfer':'924f2238292ec246f63e3a0e70b36c0f22108c491b85d1961f7ed816b3c00377'}


def check(phase,order,receipt):
    require(pin(receipt)==SEALS[phase] and receipt['plan']==pin(order) and order['phase']==phase,
            'archive order or receipt changed')
    roster = order['frames']
    require(receipt['entries']==len(roster) and receipt['raw_bytes']==2*frames.SIZE*len(roster),'missing views')
    for first in (0,1):
        for fault in (True,False):
            key = ('seed' if fault else 'reset')+str(first)
            require(frames.expected(roster,first,inject=fault)==receipt['trials'][key],'wrong cache behavior')


def counterfactual(refs,answers,order):
    api = t.api
    inputs,lookup = api.design(refs)
    require(set(answers)==set(inputs),'incomplete decisions')
    frames.validate(order['frames'])
    keyed = {(r['slot'],r['layout']):r for r in order['frames']}
    require(set(keyed)=={(r['slot'],i) for r in refs for i in (0,1)},'unmatched camera evidence')
    results = {}
    for menu in api.ALIASES:
        output = {}
        for label,first in [('verified',None),('original_first',0),('exchanged_first',1)]:
            c = Counter(references=0,wrong_image=0,same_valid_on_wrong_image=0,same_invalid_on_wrong_image=0,
                        different_on_wrong_image=0,correct=0,gain=0,loss=0,invalid=0,split_both=0,shared_both=0)
            for r in refs:
                slot,g = r['slot'],r['goal']
                ok = []
                for i in range(2):
                    donor = i if first is None else first
                    a,b = (lookup[slot,g,menu,'real',idx] for idx in (i,donor))
                    require(inputs[a]['text']==inputs[b]['text'] and inputs[a]['images']==keyed[slot,i]['rgb'] and
                            inputs[b]['images']==keyed[slot,donor]['rgb'] and (a==b)==(i==donor),'different prompt or bytes')
                    x,y = (api.decode(answers[k],menu) for k in (a,b))
                    goal = api.swap.route(g,r['order'][i])
                    c.update(references=1,correct=int(y==goal),invalid=int(y=='INVALID'),
                             gain=int(x!=goal and y==goal),loss=int(x==goal and y!=goal))
                    ok.append(y==goal)
                    if donor!=i:
                        c['wrong_image'] += 1
                        if x==y:
                            c['same_invalid_on_wrong_image' if x=='INVALID' else 'same_valid_on_wrong_image'] += 1
                        else:
                            c['different_on_wrong_image'] += 1
                if all(ok):
                    c['split_both' if g in api.swap.square.SPLIT else 'shared_both'] += 1
            if first is not None:
                require(c['split_both']==0 and c['wrong_image']==len(refs) and
                        c['correct']==output['verified']['correct']+c['gain']-c['loss'] and
                        c['same_valid_on_wrong_image']+c['same_invalid_on_wrong_image']+
                        c['different_on_wrong_image']==c['wrong_image'],'impossible stale-input counts')
            output[label] = dict(c)
        results[menu] = output
    return results


def recount():
    base = t.verify()
    catalog = plans()
    result = dict(model=pin(base),real_queries=0,new_physical_steps=0)
    for phase,(plan,refs) in t.exam.panels().items():
        order = catalog[phase]
        archive = t.exam.read(HERE/(phase+'.json'))
        check(phase,order,archive)
        doc = t.exam.read(t.HERE/(phase+'.json.gz'))
        require(order['origin']==pin(plan) and pin(doc)==base[phase]['receipts'],'wrong original log')
        answers = {v['question']:v['letter'] for v in doc['calls']}
        panels = counterfactual(refs,answers,order)
        for menu,records in panels.items():
            report = base[phase]['card']['menus'][menu]['real']
            ok = records['verified']
            require(ok['correct']==report['selected_correct'] and ok['split_both']==report['by_goal']['split']['both']
                    and ok['shared_both']==report['by_goal']['shared']['both'],'control changed')
        result[phase] = dict(archive=pin(archive),panels=panels)
    return result


if __name__=='__main__':
    result = recount()
    require(len(sys.argv)==1 and pin(result)==pin(t.exam.read(HERE/'card.json')),'different result')
    print(dump(result).decode())
