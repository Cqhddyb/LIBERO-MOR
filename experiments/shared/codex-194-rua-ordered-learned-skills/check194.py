"""Verify ordered grants independently of whether a placement succeeded."""
import plan194 as p
from plan194 import branch, components, encode, host, need, sha


def prefix(tape,states):
    return dict(commands=host.digest(tape[:280]),states=sha(encode(states[:280])),end=states[279])


def check(i,d,*,require_exclusive=True):
    t,_,parts,ticket = branch(i)
    need(set(d)=={'ticket','exclusive_at_end','physical','replay','wire','prefix','clock','views'} and
         type(d['exclusive_at_end']) is bool and (d['exclusive_at_end'] or not require_exclusive) and
         encode(d['ticket'])==encode(ticket),'wrong arm or device')
    wire,x = d['wire'],d['physical']
    host.verify(wire,[a['prompt'] for a in parts])
    need(len(d['views'])==3 and all(type(row) is list and len(row)==2 and row[0]!=row[1] and
         all(map(host.valid,row)) for row in d['views']),'wrong observation bundle')
    info = d['prefix']
    need(set(info)=={'commands','states','end'} and all(map(host.valid,info.values())) and
         info['commands']==wire['prefix'] and wire['commands']==x['commands_sha256'],'wrong command binding')
    # A local temporary view of the row lets us apply the original dual physics rubric.
    # This is NOT issued or saved as an additional native policy trial.
    doc = p.locked()[0]
    arm = doc['arms'][i]
    case = doc['cases'][arm['case']]
    mod = p.SOURCES[case['panel']]
    proof = mod.branch(case['slot'])[2]
    online = dict(clock=d['clock'],query_ticks=[q['frame']+1 for q in wire['queries']],changed_queries=[],changed_frames=[])
    r = dict(key=case['native'],goal=t.goal,condition='clean',physical=x,replay=d['replay'],effect=None,online=online)
    flags = components.validate(t,560,proof,r,mod.locked()[0])
    need(d['clock']['full']['blocked_s']<=wire['elapsed_ns']/1e9,'uncharged policy query')
    a,b = [x['dual']['atoms'][c['goal']] for c in parts]
    first = a[270:280]=='3'*10
    return dict(prefix_match=all(parts[0][k]==v for k,v in info.items()),
                first_local=first,first_final=a.endswith('3'*10),second_final=b.endswith('3'*10),
                first_lost=first and not a.endswith('3'*10),both_final=flags['local'],
                **{k:flags[k] for k in ('strict','tolerant','first_pass','ever_strict','other_run3')})


def matched(j,docs):
    need(type(j) is int and 0<=j<11 and len(docs)==2,'missing order')
    rows = {}
    for i,d in enumerate(docs,2*j):
        arm = p.locked()[0]['arms'][i]
        rows['reverse' if arm['reverse'] else 'sentence'] = check(i,d)
    need(docs[0]['views'][0]==docs[1]['views'][0] and len(rows)==2,'unmatched initial images or orders')
    return rows
