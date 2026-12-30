"""Recount named decisions, due returns and outcomes from the sealed logs and raw control streams."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-300-rua-live-split'))
from recount300 import check, compare, inputs, pin, recount, physical as evaluate, METRICS, GOALS


def unissued(rows,ctrl,card):
    check([r['index'] for r in rows]==list(range(4,16)) and len(ctrl)==32,'wrong partial batch')
    check(card['full_score'] is None and card['scheduled']==16 and card['missing_host_positions']==[0,1,2,3],
          'missing positions presented as a full score')
    counts,groups = Counter(),{}
    for row in rows:
        i = row['index']
        goal,initial = GOALS[i%2],GOALS[(i//2)%2]
        check((row['registration']['goal'],row['registration']['initial'])==(goal,initial),'wrong request')
        d = row['receipt']
        choices = [q['value'] for q in d['decisions']]
        retry = choices[0]=='true'
        valid = len(choices)==2 and choices[1]!='INVALID'
        second = valid and ((choices[1]=='true')==(goal[-1]=='r'))
        counts.update(dict(n=1,second_ok=second,retry=retry,invalid_first=choices[0]=='INVALID',
                           invalid_second=len(choices)==2 and not valid))
        controls = ctrl[4*(i//2):4*(i//2)+4]
        check(all(r['ticket']['branch']==initial and pin(r['physical'])==r['replay'] for r in controls),
              'different prefix or replay')
        grid = {r['ticket']['arm']:evaluate(r,goal) for r in controls}
        start = grid['keep']['start']
        check({v['start'] for v in grid.values()}=={start},'asymmetric state')
        answer = {}
        if valid:
            same_b = (choices[1]=='true')==(initial[-1]=='r')
            arm = (('keep','reroute_b'),('regrasp_a','both'))[int(retry)][int(not same_b)]
            answer = grid[arm]
            path, = [r for r in controls if r['ticket']['arm']==arm]
            check(d['arm']==arm and row['physical']==row['replay']['physical']==path['replay'] and
                  all(d['outcome'][k]==v for k,v in answer.items()),'different live outcome')
        else:
            check(d['arm'] is d['outcome'] is None,'partial result')
        for metric in METRICS:
            right = ('keep','regrasp_a') if goal==initial else ('reroute_b','both')
            chance = start=='wrong_bin' and grid[right[1]][metric] and not grid[right[0]][metric]
            hit = bool(answer.get(metric))
            counts.update({metric:hit,'rescuable_'+metric:chance,'rescued_'+metric:chance and retry and second and hit})
        groups[i] = answer
    for metric in METRICS:
        both = sum(all(groups[i+j].get(metric,False) for j in (0,2)) for i in (4,5,8,9,12,13))
        check(both==card['score']['paired'][metric]['same_instruction_both_starts'] and
              card['possible_full_counts'][metric]==[counts[metric],counts[metric]+4],'paired count or bound')
    return dict(physical=dict(rows=12,digest=pin(rows),ticks=sum(r['replay']['ticks'] for r in rows),
                grants=sum(len(r['receipt']['returns']) for r in rows),
                decisions=sum(len(r['receipt']['decisions']) for r in rows)),total=dict(counts))


def independent(panel,doc,card):
    rows = doc['submission']['records']
    calls = []
    unique = set()
    blocks = Counter()
    transitions = Counter()
    for row in rows:
        d = row['receipt']
        index = row['index']
        expected = 1 + sum(x['value'] in ('false','true') for x in d['decisions'])
        check(expected==len(d['returns']),'missing or extra hand-back')
        check(len(row['camera']['productions'])==2*len(d['decisions']) and row['camera']['hits']==0,
              'missing camera read')
        for j,grant in enumerate(d['returns']):
            check(grant['grant'] not in unique,'duplicate hand-back')
            unique.add(grant['grant'])
            blocks[j]+=1
        for j,q in enumerate(d['decisions']):
            check(all(v['rgb']==q['rgb'] and v['tick']==q['tick'] and v['boundary']==q['boundary']
                      for v in row['camera']['productions'][2*j:2*j+2]),'observation drift')
            transitions[index,q['field'],q['question'],q['packet'],q['value']]+=1
    for event,c in zip(doc['routes'],doc['calls'],strict=True):
        left,right = c['logits']
        check(event['field'] in ('retry_first','second_to_basket'),'unknown question')
        j = int(event['field']=='second_to_basket')
        move = ('wait','retry') if j==0 else ('tray','basket')
        name = 'INVALID' if left==right else move[int(right>left)]
        translated = {'wait':'false','retry':'true','tray':'false','basket':'true','INVALID':'INVALID'}[name]
        check(c['stage']==j and c['action']==name==event['action'] and event['question']==c['question'] and
              event['packet']==c['packet'],'skill disagreement')
        transitions[event['index'],event['field'],event['host'],event['original'],translated]-=1
        calls.append(dict(question=event['host'],packet=event['original'],answer=translated,
                          local_ns=c['local_ns'],logits=c['logits']))
    check(not any(transitions.values()),'worker reply on the wrong session')
    # Only the previous, independently measured physical controls are used here, not an old model's answers.
    _,_,controls = inputs(panel)
    reconstructed = (unissued(rows,controls,card['results']) if panel=='dev' else
                     recount(panel,rows,dict(calls=calls),controls))
    physical = reconstructed.pop('physical')
    reconstructed.pop('peer',None)
    specific = card['results']
    compare(reconstructed,dict(specific['score'],timing=specific['timing']))
    compare(dict(issued=len(unique),returned_on_tick=len(unique),complete_paths=blocks[2],
                 by_boundary=[blocks[i] for i in range(3)],unissued_after_invalid=3*len(rows)-len(unique)),
            card['handbacks'])
    compare(dict(digest=physical['digest'],grants=physical['grants'],ticks=physical['ticks'],
                 questions=physical['decisions'],positions=physical['rows']),specific)
    check(card['archive']==pin(doc),'changed submission')
    return pin([physical,reconstructed])


if __name__=='__main__':
    panel, = sys.argv[1:]
    check(panel in ('dev','transfer'),'bad panel')
    doc = json.loads(gzip.decompress((HERE/(panel+'.json.gz')).read_bytes()))
    card = json.loads((HERE/(panel+'-card.json')).read_bytes())
    print(panel,independent(panel,doc,card))
