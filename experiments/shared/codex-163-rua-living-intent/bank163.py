"""Validate opposite goals at verified Tree-40 hand-backs, before any agent is asked."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_rebuild as bank
from vla_diag_rua_rebuild import encode, need, sha, skill
from vla_diag_rua_intent import discriminates, retain

VERSION = 'rua-living-intent-v1'
ACTIONS = ('delegate','direct')  # Order of the original blocked leaves, NOT a button assignment.


def indices(group):
    need(type(group) is int and group in range(20),'invalid hand-back group')
    return (4*group+2,4*group+3)


def source(i):
    jobs,leaves = bank.reference()
    need(type(i) is int and 0<=i<80 and i%4 in (2,3), 'blocked branches only')
    job, leaf = jobs[i],leaves[i]
    bank.runner.verify(job,leaf['physical'])
    need(job['fault'] is True and job['suffix']==('RETRY' if i%4==3 else 'RETRACT') and
         job['route']==bank.runner.GOALS[(i//4)%4] and job['init']==i//16 and
         leaf['replay']==sha(encode([leaf['physical'],[v['opening'] for v in leaf['views']]])),
         'branch not verified')
    return job,leaf


def reference(i):
    job,leaf = source(i)
    p = leaf['physical']
    common = p['common']
    event = p['outcomes'][job['route']]
    return dict(requested=common['requested'],commands=common['commands'],states=common['states'],
                prefix=common['prefixes']['240'],asked240=p['requested_prefix'],
                target_mask=event['target_mask'],opening=leaf['views'][2]['opening'],
                process=sha(encode(event['process'])),strict=event['process']['terminal']['strict'])


def label(group):
    a,b = indices(group)
    left,right = source(a),source(b)
    u,v = reference(a),reference(b)
    need(all(u[k]==v[k] for k in ('prefix','asked240','target_mask','opening')) and
         left[1]['views'][:3]==right[1]['views'][:3] and left[0]['tools']==right[0]['tools'] and
         u['commands']!=v['commands'] and u['states']!=v['states'],'not a matched physical fork')
    spec = dict(version=VERSION,parent=bank.LEDGER,group=group,layout=group//4,route=left[0]['route'],
                branches=[left[0]['key'],right[0]['key']],observation=sha(encode(left[1]['views'][2])))
    return dict(key=sha(encode(spec)),**spec)


def judge(group,doc):
    need(set(doc)=={'label','rows'} and encode(doc['label'])==encode(label(group)), 'wrong fork')
    table = {}
    for i,action,row in zip(indices(group),ACTIONS,doc['rows'],strict=True):
        original = reference(i)
        need(set(row)=={'index','proof','window'} and type(row['index']) is int and row['index']==i and
             encode(row['proof'])==encode(original), 'replay does not match original motion')
        last = retain(row['window'])
        need(all(t['grip']==(1 if action=='delegate' else -1) for t in row['window']), 'wrong final command')
        table[action] = dict(release=original['strict'],retain=original['target_mask']==3 and last)
    return dict(group=group,key=doc['label']['key'],eligible=discriminates(table),table=table)


def recount(docs):
    states = [judge(g,doc) for g,doc in zip(range(20),docs,strict=True)]
    need(len({s['key'] for s in states})==20 and len({label(g)['observation'] for g in range(20)})==20,
         'duplicated state in reference')
    def split(items):
        eligible = [s for s in items if s['eligible']]
        heights = [min(v['delta_z'] for v in docs[s['group']]['rows'][0]['window']) for s in eligible]
        rules = {}
        for k in ACTIONS:
            fixed = [s['table'][k] for s in eligible]
            rules[k] = dict(release=sum(r['release'] for r in fixed),retain=sum(r['retain'] for r in fixed),
                            both=sum(all(r.values()) for r in fixed),intents=2*len(fixed))
        return dict(registered=len(items),eligible=len(eligible),
                    excluded=[s['group'] for s in items if not s['eligible']],
                    min_lift_m=[min(heights),max(heights)] if heights else None,fixed=rules)
    return dict(version=VERSION,parent=bank.LEDGER,receipts=sha(encode(docs)),states=states,
                dev=split(states[:4]),transfer=split(states[4:]),regraded=40,ticks=40*280,
                new_agent_queries=0,new_policy_trials=0)
