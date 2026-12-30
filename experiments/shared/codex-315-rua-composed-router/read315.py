"""Rebuild three proposals from authenticated hand-back logs; do not issue actions."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent/'codex-308-rua-retry-utility'
SWITCH = HERE.parent/'codex-313-rua-required-switch'
sys.path.insert(0,str(BASE))
import read308 as old
from read308 import p, need, pin
import vla_diag_rua_composed_router as api

PREVIOUS = 'cd4d9e77f335042c7f03708075132b98e054e224a72b87913d942ac2faa636a9'
PAIRS = '641e020a53e3cedd9e6c8be1fd64f5a3ac4edd5d609fc44f4689433aaa700c65'


def load(path,expected):
    data = json.loads(path.read_bytes(),object_pairs_hook=api.switch.host.wire.strict_object)
    need(pin(data)==expected,'untrusted prior card')
    return data


def collect(scope):
    grid, retry, controls, log = old.joined(scope)
    proof = p.host.read(old.PROBE/(scope+'.json.gz'))
    need(pin(proof)==log,'changed answers')
    plan,order = p.build(scope)
    answers = p.host.audit(proof,plan,p.ANCHOR)
    roster = p.prev.public()[:16] if scope=='dev' else p.prev.public()[16:]
    refs = [api.switch.reference(q,grid[q['slot'],q['goal'],q['initial']]) for q in roster]
    locations,questions = {},{}
    for j,field,keys in order:
        q,x = roster[j],refs[j]
        f,t = x['images'],x['text']
        pair = {code:answers[key] for code,key in keys.items()}
        if field=='location':
            need(j%2==0 and f not in locations and f==refs[j+1]['images'],'duplicate or mismatched location')
            locations[f] = pair
        else:
            fields = questions.setdefault((f,t),{})
            need(field not in fields,'duplicate response')
            fields[field] = pair
            if field=='retry':
                need(pair==retry[q['slot'],q['goal'],q['initial']],'prior retry changed')
    need(len(answers)==len(order)*2==len(roster)*7,'question denominator')
    source = dict(questions=old.PINS[scope],receipt=log,controls=controls)
    return (locations,questions,refs),source,proof


def prior(scope,card,source):
    before = load(BASE/'utility.json',PREVIOUS)[scope]
    need(before['inputs']==source and before['positions']==card['positions'],'different panels')
    for code,metrics in before['results'].items():
        for m,d in metrics.items():
            r = card['rules']['retry']['outcomes'][m]
            observed = d['observed']
            need(all(observed[k]==v for k,v in r['totals'][code].items()) and
                 observed['both_placements']==r['fixed_instruction'][code]['matched_both'] and
                 observed['instructions']==r['fixed_instruction']['pairs'],'old utility disagrees')
    if scope=='transfer':
        peer = load(SWITCH/'transfer.json',PAIRS)['participants']['boolean']
        need(card['controls']==peer['controls'],'different required opportunities')
        for row in card['rules'].values():
            for m,result in row['outcomes'].items():
                for name in api.AXES:
                    ref = peer['outcomes'][m][name]
                    need(result[name]['required']==ref['required']['n'] and result[name]['pairs']==ref['pairs'],
                         'pair denominator changed')


def recount(scope,proof,card):
    """Independently join by fixed offsets, logits and post-step histories (not prompt ids)."""
    _,_,bank = p.second.inputs(scope)
    n = 16 if scope=='dev' else 584
    need(card['positions']==n and len(bank)==2*n and len(proof['calls'])==7*n,'bad size')
    table = []
    for i in range(n):
        frame,g = divmod(i,2)
        arm = frame%2
        rows = bank[4*frame:4*frame+4]
        need(all(r['ticket']['branch']==p.second.GOALS[arm] and r['replay']==pin(r['physical']) for r in rows),
             'reference drift')
        flags = {r['ticket']['arm']:p.second.physical(r,p.second.GOALS[g]) for r in rows}
        table.append((flags['keep' if arm==g else 'reroute_b'], flags['regrasp_a' if arm==g else 'both']))
    def bit(index,polarity):
        no,yes = proof['calls'][index+polarity]['logits']
        return None if no==yes else int(yes>no)^polarity
    for rule,data in card['rules'].items():
        codes = {}
        for k,c in enumerate(('direct','reverse')):
            votes = codes[c] = []
            errors = dict.fromkeys(card['composition_errors'][c],0)
            for i,(hold,change) in enumerate(table):
                f,g = divmod(i,2)
                base = 14*f
                offset = base+6*g
                x,y = bit(base,k),bit(offset+2,k)
                combined = None if None in (x,y) else (x+y)%2
                votes.append({'retry':bit(offset+6,k),'mismatch':bit(offset+4,k),'composed':combined}[rule])
                known = hold['start'] in ('ready','wrong_bin')
                if not known:
                    errors['unknown'] += 1
                elif combined is None:
                    errors['invalid'] += 1
                elif (combined==1)==(hold['start']=='wrong_bin'):
                    errors['both_correct' if y==g else 'both_wrong'] += 1
                else:
                    errors['location_wrong' if y==g else 'intent_wrong'] += 1
            need(errors==card['composition_errors'][c],'composition disagreement')
            for state,row in data['by_start'].items():
                v = [a for a,paths in zip(votes,table,strict=True) if paths[0]['start']==state]
                need(row['n']==len(v) and row[c]==dict(retry=v.count(1),invalid=v.count(None)),'wrong start')
        for m,r in data['outcomes'].items():
            results = {c:[v is not None and t[v][m] for t,v in zip(table,a,strict=True)] for c,a in codes.items()}
            for c,hits in results.items():
                z = r['totals'][c]
                need(z['matched']==sum(hits) and z['gain']==sum(hit and not t[0][m] for hit,t in zip(hits,table))
                     and z['lost_to_retry']==sum(v==1 and a[m] and not b[m] for v,(a,b) in zip(codes[c],table))
                     and z['lost_to_tie']==sum(v is None and a[m] for v,(a,b) in zip(codes[c],table)),
                     'wrong branch utility')
            for name,deltas in [('fixed_instruction',((0,2),(1,3))),('fixed_images',((0,1),(2,3)))]:
                pairs = [(s+i,s+j) for s in range(0,n,4) for i,j in deltas]
                eligible = [(i,j) for a,b in pairs for i,j in ((a,b),(b,a))
                            if table[i][0]['start']=='ready' and table[j][0]['start']=='wrong_bin' and
                            [x[m] for x in table[i]+table[j]]==[True,False,False,True]]
                side = r[name]
                need(side['pairs']==len(pairs) and side['required']==len(eligible) and
                     side['both_codes']==sum(all(v[i]==0 and v[j]==1 for v in codes.values()) for i,j in eligible),
                     'wrong paired comparison')
                for c,d in codes.items():
                    h = results[c]
                    z = side[c]
                    need(z['matched_both']==sum(h[i] and h[j] for i,j in pairs) and
                         z['correct_switch']==sum(h[i] and h[j] for i,j in eligible) and
                         z['wait_on_ready']==sum(d[i]==0 for i,j in eligible) and
                         z['retry_on_wrong']==sum(d[j]==1 for i,j in eligible) and
                         z['invalid_pair']==sum(None in (d[i],d[j]) for i,j in eligible),'wrong switches')


def report(scope):
    inputs,source,proof = collect(scope)
    card = api.summarize(*inputs)
    prior(scope,card,source)
    recount(scope,proof,card)
    return dict(scope=scope,inputs=source,new_actions=0,new_model_calls=0,**card)


if __name__=='__main__':
    need(sys.argv[1:] in (['write'],['verify']),'expected write or verify')
    output = {scope:report(scope) for scope in p.PHASES}
    path = HERE/'matched.json'
    if sys.argv[1]=='write':
        with path.open('x',encoding='utf8',newline='\n') as out:
            out.write(json.dumps(output,sort_keys=True,indent=2,allow_nan=False)+'\n')
    load(path,pin(output))
    print(pin(output))
    for scope,card in output.items():
        for rule,row in card['rules'].items():
            side = row['outcomes']['witnessed']['fixed_instruction']
            print(scope,rule,*(side[c]['correct_switch'] for c in api.probe.CODES),side['both_codes'],'/',side['required'])
