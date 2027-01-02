"""Check the fixture keys, event edits and paired judge totals with set operations."""
from collections import defaultdict
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parents[2]/'scripts')]
import vla_diag_rua_request_judge as j
from vla_diag_rua_request_judge import check

KIT = 'b393b88b4928ca9ea9e90074125ddcca5120a1cff8083364c70c417faac46d31'
CARD = '4e7d8d3fbd20f4bcf605953c5182678f2f82ec047e6e1ff25b640bdbe860b495'


def verify_kit(kit,index):
    check(j.stamp(kit)==KIT,'kit drift')
    held = {}
    for phase in ('pilot','remaining'):
        for r in j.read(j.BASE/(phase+'.json'))['rows']:
            for case, detail in r['cases'].items():
                held[r['task'],r['slot'],case] = detail
    lookup = {q['id']:q for q in kit['questions']}
    check(len(lookup)==len(index)==640 and len(held)==50,'question coverage')
    for (task,i,case,req,kind,writer,claim),(uid,truth) in index.items():
        current = lookup[uid]
        check((current['last_writer'],current['agent_report'])==(writer,claim),'metadata drift')
        base = held[task,i,case]
        positive = (case == 'full_'+req)
        check(positive==base[req]['strict'],'unexpected hold truth')
        check(truth is (positive and kind in ('observed','contact_11th_last')),'key drift')
        first, last = (0,2) if req=='a' else (2,4)
        words = [current['atoms'][k] for k in current['required']]
        left,right = base['atoms'][first:last]
        if kind=='missing_clause_penultimate':
            left = left[:38]+'0'+left[39:]
        check(words==[left,right], 'wrong predicate edit')
        contact = {k for k,b in enumerate(current['finger_contact']) if b=='1'}
        check(contact=={'contact_10th_last':{30},'contact_11th_last':{29}}.get(kind,set()),'contact edit')
    return lookup


def predict(q,rule):
    held = {i for i,x in enumerate(q['finger_contact']) if x=='0'}
    labels = q['default_required'] if rule=='original_goal' else q['required']
    a,b = [{i for i,x in enumerate(q['atoms'][k]) if x=='1'} for k in labels]
    hits = (a|b if rule=='either_clause' else a&b) & held
    if rule=='last_frame':
        return 39 in hits
    if rule=='requires_done' and q['agent_report']=='FAILED':
        return False
    if rule=='direct_only' and q['last_writer']=='skill':
        return False
    return set(range(30,40))<=hits


def outcome(ids, truth, accepted):
    return dict(n=len(ids), positive=len(ids & truth), accepted=len(ids & accepted),
                false_accept=len(ids & (accepted-truth)),false_reject=len(ids & (truth-accepted)),
                correct=len(ids-(truth^accepted)))


def verify_counts(report, lookup, index, predictions=None):
    for rule, summary in report['judges'].items():
        if predictions is None:
            accepted = {k for k,(uid,_) in index.items() if predict(lookup[uid],rule)}
        else:
            accepted = {k for k,(uid,_) in index.items() if predictions[uid]}
        truth = {k for k,(_,t) in index.items() if t}
        check(summary['matches_fixtures'] is (truth==accepted), 'unexpected match')
        for field in ('holds','boundary'):
            ids = {k for k in index if (k[4]=='observed') == (field=='holds')}
            conditions = defaultdict(set)
            for k in ids:
                conditions[k[3 if field=='holds' else 4]].add(k)
            d = outcome(ids,truth,accepted)
            def with_label(axis, subset, label):
                return {k[:axis]+k[axis+1:] for k in ids & subset if k[axis]==label}
            def flips(axis,v,w):
                return with_label(axis,accepted,v)^with_label(axis,accepted,w)
            d.update(by_condition={k:outcome(v,truth,accepted) for k,v in conditions.items()},
                     groups=len(ids)//4, pairs_per_axis=len(ids)//2,
                     all_four_correct=len(ids)//4-len({k[:5] for k in ids & (accepted^truth)}),
                     writer_flips=len(flips(5,'direct','skill')), report_flips=len(flips(6,'DONE','FAILED')))
            if field=='holds':
                a,b = [with_label(3,truth,r) for r in ('a','b')]
                u,v = [with_label(3,accepted,r) for r in ('a','b')]
                d.update(goal_contrasts=len(a^b), missed_contrasts=len((a^b)-(u^v)),
                         reversed_contrasts=len(((a-b)&(v-u)) | ((b-a)&(u-v))))
            check(j.encode(summary[field])==j.encode(d),rule+' '+field)


if __name__=='__main__':
    kit,index = j.build()
    doc = j.example()
    verify_counts(doc, verify_kit(kit,index), index)
    check(j.stamp(doc)==CARD,'example drift')
    if sys.argv[1:] == ['--new']:
        j.write(HERE/'example.json',doc)
    check(j.stamp(j.read(HERE/'example.json'))==CARD,'published card changed')
    print(j.text_card(doc))
    print('Independent set verification passed:', CARD)
