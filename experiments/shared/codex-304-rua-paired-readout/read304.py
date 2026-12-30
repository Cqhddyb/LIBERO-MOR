"""Crossed first-decision analysis from frozen logs. Does not rescore the policy."""
from collections import Counter
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]/'scripts'),str(HERE.parent/'codex-300-rua-live-split')]
import vla_diag_rua_paired_readout as helper
import recount300 as previous
import verify300
from recount300 import pin,check


def read(scope):
    parent = verify300.verify(scope)
    rows,peer,controls = previous.inputs(scope)
    calls = {q['question']:q for q in peer['calls']}
    check(len(calls)==len(peer['calls'])==2*len(rows),'different question coverage')
    data = []
    for i,row in enumerate(rows):
        ref = controls[4*(i//2)]
        t = ref['ticket']
        reg = row['registration']
        ask = row['receipt']['decisions'][0]
        reply = calls[ask['question']]
        check(t['branch']==reg['initial'] and t['handback']==row['receipt']['returns'][0]['end']['state']
              and ask['tick']==280 and ask['field']=='retry_first' and ask['packet']==reply['packet'] and
              ask['value']==reply['answer'],'misbound readout')
        label = previous.physical(ref,reg['goal'])['start']
        data.append(dict(reset=t['reset'],instruction=reply['prompt'],frames=pin(ask['rgb']),state=label,
                         answer=ask['value'],logits=reply['logits']))
    doc = helper.summarize(data)
    check(doc['resets']==(4 if scope=='dev' else 146),'reset identity')
    # A second, direct recount by index (not by prompt/image grouping). Index 2*b+g.
    def gap(x):
        return x['logits'][1]-x['logits'][0]
    for name,pairs in [('fixed_instruction',[(0,2),(1,3)]),('fixed_frames',[(0,1),(2,3)])]:
        counts = Counter()
        for i in range(0,len(data),4):
            for j,k in pairs:
                a,b = data[i+j],data[i+k]
                check((a['instruction']==b['instruction'])==(name=='fixed_instruction') and
                      (a['frames']==b['frames'])==(name=='fixed_frames'),'axis reversal')
                if {a['state'],b['state']}=={'ready','wrong_bin'}:
                    d = (gap(a)-gap(b))*(1 if a['state']=='wrong_bin' else -1)
                    counts['positive' if d>0 else 'negative' if d<0 else 'tied'] += 1
        check(all(counts[k]==doc[name]['delta'][k] for k in ('positive','negative','tied')),'recount')
    return dict(parent=parent,inputs=pin(data),**doc)


if __name__=='__main__':
    check(sys.argv[1:] in (['verify'],['freeze']),'freeze or verify')
    target = HERE/'readout.json'
    report = {k:read(k) for k in ('dev','transfer')}
    if sys.argv[1]=='freeze':
        target.open('x',encoding='utf8',newline='\n').write(json.dumps(report,indent=2,sort_keys=True)+'\n')
    check(pin(report)==pin(json.loads(target.read_bytes())),'different report')
    print(pin(report),report)
