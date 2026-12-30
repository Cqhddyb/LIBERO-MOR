"""Join the frozen 324 choices to 319. No policy search or refitting on target outcomes."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import freeze324 as f
from freeze324 import pin, need, h, panel, reference as ref, HERE

COMMITMENT = '2caf125bab2eb1d843b7e1d25ae2e3359aa08b01f1633af4f815d092af944860'
POLICY = '3ce5b19421b69cc72b6e673110d91573a8349c4f9038fb4e3c8f333173a61728'
DECISIONS = 'f12b07e720bfd7c21ed16c1c4c241d198053f9ae5569c81891278a4d4787034c'
CONTROLS = 'dd4d71703f80be5137e066932a28ad1126aff53a20259fab31fcfd87007e8260'
CARD = '11df651e3e0d5190d9ebb3aa35ed317453fe8fcc7c0a3fe37e08d0057262fee0'
RULES = ('text','wait','retry')
OP = ref.opportunities


def commitments():
    # First check the untouched reconstruction on the source. Score the stored decisions, not the rebuild.
    doc,policy,rebuilt = f.verify()
    actions = panel.read(HERE/'decisions.json.gz')
    questions = f.target()
    need(pin(doc)==COMMITMENT and pin(policy)==doc['policy']==POLICY and not doc['target_outcomes_read'] and
         pin(actions)==pin(rebuilt)==doc['decisions']==DECISIONS and pin(questions)==doc['inputs'],
         'changed commitment, rule, roster or decisions')
    return questions,actions


def bind(questions,actions,tab):
    """No choosing B or guessing missing positions from the observed outcomes."""
    records = {}
    for q,a in zip(questions,actions,strict=True):
        goal,initial = q['goal'],q['initial']
        key = q['slot'],goal,initial
        need(a['input']==pin(q) and a['first'] in RULES[1:] and type(a['seen']) is bool and
             (a['seen'] or a['first']=='wait') and a['second']==f.baseline.destination(q['instruction']) and
             key in tab and key not in records,'changed input, decision or key')
        b = 'r' if a['second']=='basket' else 'p'
        need(b==goal[-1],'different second destination')
        choices = [h.route(initial,(retry,b))[0] for retry in (False,True)]
        both = tab[key]
        paths = OP.paths(initial,goal,both)
        for m,k in paths['paths'].items():
            hits = tuple(both[c][m] for c in choices)
            need(hits==dict(wait_only=(True,False),retry_only=(False,True),neither=(False,False),
                            either=(True,True))[k],'wrong physical arm')
        answers = {k:both[c] for k,c in zip(RULES[1:],choices,strict=True)}
        records[key] = dict(text=q['instruction'],seen=a['seen'],choice=a['first'],paths=paths,
                            outcomes=dict(answers,text=answers[a['first']]))
    need(set(records)==set(tab),'incomplete binding')
    return records


def rate(hits,n):
    need(0<=hits<=n,'invalid denominator')
    return dict(n=n,passed=hits,rate=hits/n if n else None)


def differences(x,y):
    """Directed change y -> x, counting gross gains and losses before the net."""
    need(len(x)==len(y) and all(type(v) is bool for row in (x,y) for v in row),'incomplete or nonbinary outcomes')
    gain = sum(a and not b for a,b in zip(x,y))
    loss = sum(b and not a for a,b in zip(x,y))
    need(gain-loss==sum(x)-sum(y),'unpaired delta')
    return dict(gain=gain,loss=loss,net=gain-loss,net_rate=(gain-loss)/len(x) if x else None)


def summarize(records,metric):
    pairs = defaultdict(list)
    rows = list(records.values())
    for (slot,goal,initial),v in records.items():
        pairs[slot,goal].append(v)
    for pair in pairs.values():
        need(len(pair)==2 and len({(r['text'],r['choice'],r['seen']) for r in pair})==1,
             'different text, provenance or choice across starts')
    labels = [OP.category([r['paths'] for r in pair],metric) for pair in pairs.values()]
    counts = Counter(labels)
    success = {k:[r['outcomes'][k][metric] for r in rows] for k in RULES}
    measures = {}
    for rule,hits in success.items():
        joint = [all(r['outcomes'][rule][metric] for r in pair) for pair in pairs.values()]
        required = [hit for hit,k in zip(joint,labels,strict=True) if k=='must_switch']
        need(not any(required),'constant first choice passed an obligatory switch')
        measures[rule] = dict(positions=rate(sum(hits),len(rows)),pairs=rate(sum(joint),len(pairs)),
                              required=rate(sum(required),len(required)))
    # Independent check using the categorical options, not lookup of realized boolean outcomes.
    states = [r['paths']['paths'][metric] for r in rows]
    for k in RULES:
        counted = sum(v=='either' or v==(r['choice'] if k=='text' else k)+'_only' for v,r in zip(states,rows))
        need(counted==sum(success[k])<=len(rows)-states.count('neither'),'inconsistent path coverage')
    return dict(rules=measures,pair_types=dict(pairs=len(pairs),**{k:counts[k] for k in OP.GROUPS}),
                text_minus={k:differences(success['text'],success[k]) for k in RULES[1:]})


def report():
    questions,actions = commitments()
    bank = panel.read(panel.CONTROL/'rest.json.gz')
    need(pin(bank)==CONTROLS and len(bank)==1280,'different target records')
    card = ref.report('rest',f.VIEWS,bank)
    need(pin(card)==CARD==pin(panel.read(panel.CONTROL/'rest-card.json')),'control recount differs')
    records = bind(questions,actions,ref.card.grid(bank))
    groups = {}
    for key,seen,n,nt in [('all',None,640,88),('seen',True,612,84),('unseen',False,28,4)]:
        group = {k:v for k,v in records.items() if seen is None or v['seen']==seen}
        need(len(group)==n and len({r['text'] for r in group.values()})==nt,'changed language stratum')
        groups[key] = dict(positions=n,instructions=nt,retries=sum(v['choice']=='retry' for v in group.values()),
                           outcomes={m:summarize(group,m) for m in OP.METRICS})
    for m in OP.METRICS:
        total,seen,unseen = [groups[k]['outcomes'][m] for k in ('all','seen','unseen')]
        need(total['pair_types']==card['opportunities']['pairs']['fixed_goal'][m],'pair denominator drift')
        need(unseen['rules']['wait']==unseen['rules']['text'],'unknown text used retry')
        for k in RULES:
            for measure in ('positions','pairs','required'):
                for count in ('n','passed'):
                    need(total['rules'][k][measure][count]==sum(x['rules'][k][measure][count] for x in (seen,unseen)),
                         'language subtotals do not sum')
    return dict(schema='locked-text-transfer-v1',commitment=COMMITMENT,decisions=DECISIONS,policy=POLICY,
                control_ledger=CONTROLS,control_report=CARD,model_calls=0,new_episodes=0,
                participant_score=None,groups=groups)


if __name__=='__main__':
    need(sys.argv[1:] in (['write'],['verify']),'expected write or verify')
    result = report()
    file = HERE/'transfer.json'
    if sys.argv[1]=='write':
        with file.open('x',encoding='utf8',newline='\n') as dest:
            dest.write(json.dumps(result,allow_nan=False,sort_keys=True,indent=2)+'\n')
    need(pin(panel.read(file))==pin(result),'different published transfer')
    print(pin(result))
    for name,group in result['groups'].items():
        print(name,group['positions'],group['instructions'],group['retries'])
        for m,item in group['outcomes'].items():
            print(m,'required',item['pair_types']['must_switch'],
                  {k:[r[t]['passed'] for t in ('positions','pairs','required')] for k,r in item['rules'].items()},
                  {k:[r['gain'],r['loss']] for k,r in item['text_minus'].items()})
