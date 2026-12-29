"""Compare each standalone subcard against its upstream repository evaluator."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import graph277 as g
import flow277 as f
from graph277 import header, m, tree, policy, need, e, old, pin


def full_reference(name,parts):
    doc = {}
    for s in f.SPLITS:
        doc[s] = [dict(question=k,answer=v) for k,v in parts[s][name].items()]
    return doc


def match_summary(ours,ref):
    counts = ref['combined']
    need(ours['all']['strict']==counts['verified_strict_per_registered'] and
         ours['all']['given_observed']==counts['strict_given_terminal'] and
         ours['normal']['strict']==ref['normal']['verified_strict_per_registered'] and
         ours['blocked']['strict']==ref['interrupted']['verified_strict_per_registered'] and
         ours['declaration']==counts['declaration'] and ours['low_impact']['n']==counts['tolerant_given_terminal']['n'] and
         ours['low_impact']['d']==counts['scheduled'] and
         all(ours[k]==ref[k] for k in ('correct_pick','correct_route','appropriate_both')) and
         ours['eligible']==ref['eligible_pairs'],'different registered, physical or decision counts')


def check(result,parts):
    panels = result['panels']
    if 'native' in panels:
        bank = old.bank()
        answers = {k:w for s in f.SPLITS for k,w in parts[s]['native'].items()}
        doc = bank.transcript(answers)
        base = bank.score(doc)
        import vla_diag_rua_tree_panel as full
        both = full.compare(bank,{'submission':doc})
        for s in f.SPLITS:
            ours = result[s]['native']['score']
            match_summary(ours,base[s])
            col = both[s]['peers']['submission']
            need(ours['all_four']==col['all_four']['verified_per_scheduled'] and
                 ours['strict_both']==col['normal_and_blocked']['verified_per_scheduled'],'different native groups')
    if 'dialogue' in panels:
        doc = dict(full_reference('dialogue',parts),protocol=e.locked())
        base = m.parent.bench.score(doc)
        for s in f.SPLITS:
            ours = result[s]['dialogue']['score']
            for mode in f.MODES:
                a = ours['columns'][mode]; c = base[s]['columns'][mode]
                match_summary(a,c)
                need(a['all_four']==c['all_four']['verified_per_registered'] and a['placement']==c['placement'] and
                     a['conditional_strict20']==c['strict20']['given_observed'] and
                     a['strict_both']==c['normal_and_blocked']['verified_per_registered'],'different clarification groups')
            for x,y in [('ask_ambiguous','ambiguous_asked'),('ask_clear','explicit_asked'),('selective','selective'),
                        ('both_after_ask','after_ask_both_placements')]:
                need(ours[x]==base[s]['questions'][y],'different clarification opportunities')
            for k,delta in ours['changes'].items():
                need(delta==base[s]['contrasts'][k]['all']['strict'],'different matched outcomes')
    if 'headers' in panels:
        doc = dict(full_reference('headers',parts),contract=m.locked())
        base = header.score(doc)
        for s in f.SPLITS:
            ours = result[s]['headers']
            need(dict(ours['score'],registered=len(policy.cases(s)),worker_inputs=ours['distinct'],reused_275=0)==base[s],
                 'different fixed hand-back summary')
    return result


def example(fixture,panels,sources):
    words = {}
    for dataset in sources:
        for r in dataset:
            k,v = r['question'],r['answer']
            need(words.setdefault(k,v)==v,'different replies to identical requests')
    result,doc,parts = f.evaluate(fixture,panels,lambda k,v:words[k])
    need(len(words)==result['distinct'] and f.recount(fixture,doc)==(result,parts),'unused example answer')
    check(result,parts)
    return doc,result


def native(fixture):
    import card137
    card137.checked()
    records = e.skill.read(old.HERE/'answers.json')['answers']
    return example(fixture,('native',),[records])


def fixed(fixture):
    import card276
    m.parent.checked(); card276.checked()
    sources = []
    for root in (e.HERE,m.HERE):
        data = e.skill.read(root/'answers.json')
        sources.extend(data[s] for s in f.SPLITS)
    return example(fixture,('dialogue','headers'),sources)


def demo(fixture):
    import example_worker
    result,doc,parts = f.evaluate(fixture,f.PANELS,lambda k,v:example_worker.decide(v['text'],None,None))
    need(f.recount(fixture,doc)==(result,parts),'changed template')
    return doc,check(result,parts)


if __name__=='__main__':
    graph = g.build()
    for test in (native,demo):
        doc,r = test(graph)
        print(test.__name__,pin(doc),pin(r));f.show(r)
