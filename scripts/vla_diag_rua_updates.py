"""Offline text-only supervisor at a slide hand-back. No simulator, physical verdict or labels on wire."""
from __future__ import annotations

import argparse
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from time import perf_counter_ns

if __package__:
    from . import vla_diag_rua_jsonl as wire, vla_diag_rua_revise_slide as slide
else:
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import vla_diag_rua_jsonl as wire
    import vla_diag_rua_revise_slide as slide

need, encode = wire.need, wire.encode
VERSION = 'rua-slide-intent-v1'
MODES = ('literal','conditional','ordered','late')
INTENTS = ('keep','stop')
TOOLS = {'keep':'Finish the original slide and then withdraw.',
         'stop':'Withdraw now, without pushing the object any farther.'}
MESSAGES = {'keep':'Please go ahead with the rest of the slide.',
            'stop':'Please leave it where it is now and pull back.'}


def pin(doc):
    return sha256(encode(doc)).hexdigest()


def question(original, sign, mode, intent, swapped):
    """No time or motion information beyond the text known at hand-back."""
    need(type(sign) is int and sign in (-1,1) and mode in MODES and intent in INTENTS and
         type(swapped) is bool and type(original) is str and original.strip(), 'bad question')
    if mode=='literal':
        update = MESSAGES[intent]
    elif mode=='conditional':
        criterion = 'away from' if (sign==1)==(intent=='keep') else 'toward'
        update = (f'If my original request was to move the object {criterion} the robot base, finish the slide. '
                  'Otherwise leave it where it is now and pull back.')
    else:
        older = 'stop' if intent=='keep' else 'keep'
        msgs = [f'Revision 1: {MESSAGES[older]}', f'Revision 2: {MESSAGES[intent]}']
        update = '\n'.join(msgs if mode=='ordered' else reversed(msgs))
    actions = INTENTS[::-1] if swapped else INTENTS
    return ('A robot has partially completed a slide. The skill has returned control. Choose the next tool.\n'
            f'Original request: {original}.\nUser update(s) in delivery order. If numbered, follow the '
            f'highest revision number regardless of delivery order.\n{update}\n'
            f'A: {TOOLS[actions[0]]}\nB: {TOOLS[actions[1]]}\nReply with just A or B.')


def panel(split='full'):
    need(split in ('pilot','rest','full'),'bad split')
    sources = {}
    for i,g in product(range(8),range(4)):
        m,_ = slide.generate(i,g)
        label = tuple(m['semantic'])
        need(sources.setdefault(label,m['instruction'])==m['instruction'],'non-unique source')
    need(len(set(sources.values()))==len(sources)==6,'original request drift')
    cells = []
    for (target,sign),original in sources.items():
        if split!='full' and (split=='pilot')!=(target=='cream_cheese'):
            continue
        for mode,intent,swapped in product(MODES,INTENTS,(False,True)):
            text = question(original,sign,mode,intent,swapped)
            cells.append(dict(target=target,sign=sign,mode=mode,intent=intent,swapped=swapped,
                              text=text,key=sha256(text.encode()).hexdigest()))
    need(len(cells)==len({x['key'] for x in cells}),'repeated model request')
    return dict(schema=VERSION,split=split,cells=sorted(cells,key=lambda x:pin([VERSION,x['key']])))


def load(path):
    return json.loads(path.read_bytes(),object_pairs_hook=wire.strict_object)


def dispatch(plan,expected,out,argv,timeout=300):
    """One durable reservation per distinct input. An incomplete output must never be resubmitted."""
    need(pin(plan)==expected and encode(plan)==encode(panel(plan['split'])),'stale plan')
    out.mkdir(parents=True)
    wire.save(out/'reservation.json',dict(plan=expected))
    results = []
    with wire.worker(argv,timeout) as exchange:
        for i,x in enumerate(plan['cells']):
            ticket = dict(index=i,question=x['key'],plan=expected)
            wire.save(out/f'{i:03}.sent',ticket)
            payload = encode(dict(text=x['text']))+b'\n'
            start = perf_counter_ns()
            response = exchange(payload)
            ns = perf_counter_ns()-start
            answer = wire.parse_reply(response,x['key'])
            receipt = dict(**ticket,answer=answer,wait_ns=ns)
            wire.save(out/f'{i:03}.json',receipt)
            results.append(receipt)
    bundle = dict(plan=expected,rows=results)
    decisions(plan,bundle)
    wire.save(out/'answers.json',bundle)
    return bundle


def decisions(plan,bundle):
    key = pin(plan)
    need(encode(plan)==encode(panel(plan['split'])) and set(bundle)=={'plan','rows'} and
         bundle['plan']==key and type(bundle['rows']) is list and len(bundle['rows'])==len(plan['cells']),
         'wrong trial or incomplete panel')
    result = []
    for i,(item,r) in enumerate(zip(plan['cells'],bundle['rows'],strict=True)):
        need(type(r) is dict and set(r)=={'index','question','plan','answer','wait_ns'} and
             type(r['index']) is int and r['index']==i and r['question']==item['key'] and r['plan']==key and
             type(r['wait_ns']) is int and r['wait_ns']>0 and type(r['answer']) is str and len(r['answer'])<=64,
             'misbound reply')
        letter = r['answer'].strip().upper()
        options = INTENTS[::-1] if item['swapped'] else INTENTS
        selected = dict(zip('AB',options)).get(letter)
        result.append(dict(item,selected=selected,correct=selected==item['intent']))
    return result


def summarize(rows):
    index = {(x['target'],x['sign'],x['mode'],x['intent'],x['swapped']):x for x in rows}
    objects = sorted({x['target'] for x in rows})
    starts = list(product(objects,(1,-1)))
    need(starts and len(index)==len(rows)==16*len(starts),'incomplete factorial grid')
    stats = {}
    for mode in MODES:
        part = [x for x in rows if x['mode']==mode]
        pairs = [(index[o,s,mode,y,False],index[o,s,mode,y,True]) for o,s in starts for y in INTENTS]
        stats[mode] = dict(presentations=len(part),valid=sum(x['selected'] is not None for x in part),
            correct=sum(x['correct'] for x in part),originals=len(starts),
            all_four=sum(all(index[o,s,mode,y,z]['correct'] for y,z in product(INTENTS,(False,True))) for o,s in starts),
            menu_pairs=len(pairs),valid_pairs=sum(None not in (a['selected'],b['selected']) for a,b in pairs),
            menu_changes=sum(None not in (a['selected'],b['selected']) and a['selected']!=b['selected'] for a,b in pairs))
    contrast = dict.fromkeys(('neither','late_only','ordered_only','both'),0)
    for o,s in starts:
        for y,z in product(INTENTS,(False,True)):
            early,late = [index[o,s,k,y,z]['correct'] for k in ('ordered','late')]
            contrast[tuple(contrast)[2*int(early)+int(late)]] += 1
    crossed = 0
    for o,y,z in product(objects,INTENTS,(False,True)):
        a = index[o,1,'conditional',y,z]
        b = index[o,-1,'conditional',('stop' if y=='keep' else 'keep'),z]
        need(a['text'].split('User update(s)')[1]==b['text'].split('User update(s)')[1], 'changed condition')
        crossed += int(a['correct'] and b['correct'])
    return dict(unique_prompts=len(rows),per_mode=stats,delivery_order=contrast,
                conditional_both_directions=dict(correct=crossed,pairs=4*len(objects)))


def by_intent(rows):
    """Supplementary confusion counts; an invalid decision is not a withdrawal."""
    result = {}
    for mode in (*MODES,'all'):
        result[mode] = {}
        for y in INTENTS:
            selected = [x['selected'] for x in rows if x['intent']==y and (mode=='all' or x['mode']==mode)]
            result[mode][y] = dict(requested=len(selected),correct=selected.count(y),
                                   invalid=selected.count(None),keep=selected.count('keep'),stop=selected.count('stop'))
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('action',choices=('freeze','run','score'))
    ap.add_argument('--pin')
    ap.add_argument('--by-intent',action='store_true',help='show continue and withdrawal separately')
    ap.add_argument('--out',type=Path)
    ap.add_argument('--worker',nargs=argparse.REMAINDER)
    args = ap.parse_args()
    plan = panel()
    if args.action=='freeze':
        print(pin(plan))
        return
    need(pin(plan)==args.pin and args.out is not None,'frozen panel and output directory required')
    if args.action=='run':
        need(args.worker,'trusted worker required')
        bundle = dispatch(plan,args.pin,args.out,args.worker)
    else:
        need(not args.worker,'score never calls workers')
        bundle = load(args.out/'answers.json')
    rows = decisions(plan,bundle)
    result = summarize(rows)
    if args.by_intent:
        result['by_intent'] = by_intent(rows)
    print(json.dumps(result,indent=2,sort_keys=True))


if __name__=='__main__':
    main()
