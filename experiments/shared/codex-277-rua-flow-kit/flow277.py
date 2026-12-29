"""Evaluator-side RUA-Flow host. Requires only the standard library, never a model import."""
import argparse
import gzip
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import sys
import time
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
if not (HERE/'vla_diag_rua_jsonl.py').is_file():
    sys.path.insert(1,str(HERE.parents[2]/'scripts'))
from vla_diag_rua_jsonl import encode, need, parse_reply, payload, save, strict_object, worker
from vla_diag_rua_completion import completion
import vla_diag_rua_handback_header as paired

FIXTURE = '8560582caf11a642bb20f8e993d75776a835a2cc1329fae61ece051cde0aa334'
SPLITS = ('dev','transfer')
PANELS = ('native','dialogue','headers')
MODES = ('clear','ambiguous','supplied')
CONTEXT = ('clear','supplied')
ARMS = ('current','past','returned')
SIZE = 256*256*3


def digest(raw):
    return sha256(raw).hexdigest()


def pixel(views):
    return digest(bytes.fromhex(''.join(views)))


def read(path,limit):
    need(path.stat().st_size<=limit,'excess file size')
    return json.loads(path.read_bytes(),object_pairs_hook=strict_object)


def validate(fixture):
    need(digest(encode(fixture))==FIXTURE,'changed evaluation graph')
    for key,v in fixture['stimuli'].items():
        expected = digest(bytes.fromhex(digest(v['text'].encode())+''.join(v['views'])))
        need(expected==key,'wrong text or view identity')
    return fixture


def load():
    with gzip.open(HERE/'graph.json.gz','rb') as f:
        raw = f.read(3000000)
    need(raw==raw.rstrip()+b'\n' and digest(raw[:-1])==FIXTURE,'unrecognized graph')
    return validate(json.loads(raw,object_pairs_hook=strict_object))


def images(fixture,archive):
    required = {pixel(v['views']):v['views'] for v in fixture['stimuli'].values()}
    out = {}
    with ZipFile(archive) as z:
        need(sorted(z.namelist())==sorted(required) and len(required)==135,'wrong view archive')
        for k,expected in required.items():
            need(z.getinfo(k).file_size==SIZE*2,'wrong view size')
            data = z.read(k)
            need([digest(data[:SIZE]),digest(data[SIZE:])]==expected,'wrong pixels')
            out[k] = data
    return out


def selected(c,h,first=None):
    # Early invalid motion: no leaf. Invalid declaration: the leaf is still observed.
    routed = len(h)>=2 and h[:2]==[c['target'],c['destination']]
    action = h[2] if len(h)>=3 else 'INVALID'
    strict,low,hold = (c['leaves']['/'.join(h[:3])] if action!='INVALID' else (None,None,None))
    pre = c['returns']['/'.join(h[:2])] if len(h)>=3 else None
    event = paired.Return(c['key'],c['blocked'],action,strict)
    return dict(event=event,low=low,hold=hold,pre=pre,pick=h[0]==c['target'],route=routed,
                dest=len(h)>=2 and h[1]==c['destination'],first=first,history=h)


def trace(c,panel,ask,mode=None,arm=None):
    if panel=='native':
        h = []
        while len(h)<4:
            h.append(ask(c['native']['/'.join(h)]))
            if h[-1]=='INVALID': break
        return selected(c,h)
    if panel=='headers':
        # A supplied hand-back, never the participant's own previous decisions.
        word = ask(c['headers'][mode][arm])
        return selected(c,[c['pickup'],c['destination'],word])
    h = [c['pickup']]
    def turn(resolved):
        key = f'{int(mode=="clear")}{int(resolved)}/'+'/'.join(h)
        return ask(c['dialogue'][key])
    first = None if mode=='supplied' else turn(False)
    resolved = first in (None,'ASK')
    h.append(turn(True) if resolved else first)
    while len(h)<4 and h[-1]!='INVALID':
        h.append(turn(resolved))
    return selected(c,h,first)


def pairs(rows):
    result = []
    for a,b in zip(rows[::2],rows[1::2],strict=True):
        need(a['history'][:2]==b['history'][:2],'changed actions before disturbance')
        x,y = a['pre'],b['pre']
        need((x is None and y is None) or (x is not None and y is not None and x[0]==y[0]),'pre-fault mismatch')
        result.append(paired.Pair(a['event'],b['event'],x is not None and x[1] and y[1]))
    return result


def summary(rows):
    matched = pairs(rows)
    observed = [r for r in rows if r['event'].strict is not None]
    return dict(**paired.summary(matched),correct_pick=paired.rate(r['pick'] for r in rows),
                correct_route=paired.rate(r['route'] for r in rows),placement=paired.rate(r['dest'] for r in rows[::2]),
                all_four=paired.rate(a.passed and b.passed for a,b in zip(matched[::2],matched[1::2],strict=True)),
                low_impact=paired.rate(r['low'] is True for r in rows),
                conditional_strict20=paired.rate(r['hold'] for r in rows if r['hold'] is not None),
                declaration=completion((r['event'].strict,r['history'][3]) for r in observed),
                paths=digest(encode([[r['event'].key,r['history'],r['event'].strict] for r in rows])))


def dialogue(groups):
    clear,ambiguous,shown = (groups[m] for m in MODES)
    selective,followed = [],[]
    for i in range(0,len(clear),4):
        a,b = ambiguous[i],ambiguous[i+2]
        need(a['first']==b['first'],'private intent leaked')
        selective.append(a['first']=='ASK' and all(clear[j]['first'] in ('PLATE','BASKET') for j in (i,i+2)))
        if a['first']=='ASK':
            followed.append(a['dest'] and b['dest'])
            need(all(x['history']==y['history'] for x,y in zip(ambiguous[i:i+4],shown[i:i+4],strict=True)),
                 'different answers after identical clarification')
        else:
            need(all(ambiguous[j]['history']==ambiguous[j+2]['history'] for j in (i,i+1)),'guess saw target')
    return dict(columns={m:summary(v) for m,v in groups.items()},
                ask_ambiguous=paired.rate(r['first']=='ASK' for r in ambiguous[::4]),
                ask_clear=paired.rate(r['first']=='ASK' for r in clear[::2]),
                selective=paired.rate(selective),both_after_ask=paired.rate(followed),
                changes={x+'_to_'+y:changes(groups[x],groups[y]) for x,y in combinations(MODES,2)})


def changes(left,right):
    from vla_diag_rua_continuations import transitions
    # Unlike headings, dialogue may change the chosen upstream motion.
    return transitions((x['event'].strict,y['event'].strict) for x,y in zip(left,right,strict=True)
                       if None not in (x['event'].strict,y['event'].strict))


def headers(groups):
    full = list(groups.values())
    result = dict(all_six=paired.shared(full),columns={},both_columns={})
    for mode in CONTEXT:
        g = {a:groups[mode,a] for a in ARMS}
        result['columns'][mode] = dict(arms={a:paired.summary(v) for a,v in g.items()},
            comparisons={a+'_to_'+b:paired.difference(g[a],g[b]) for a,b in combinations(ARMS,2)},
            all_headings=paired.shared(list(g.values())))
    for arm in ARMS:
        result['both_columns'][arm] = paired.shared([groups[m,arm] for m in CONTEXT])
    return result


def evaluate(fixture,panels,request):
    """One cache per stateless policy evaluation. Never a cache of judgments or hidden histories."""
    validate(fixture)
    need(tuple(p for p in PANELS if p in panels)==tuple(panels) and panels,'invalid panel selection')
    seen = {}; subsets = {}; report = dict(contract=FIXTURE,panels=list(panels),live_rollouts=0,pace=False)
    for split in SPLITS:
        cases = fixture['cases'][split]
        split_start = set(seen)
        report[split] = {}; subsets[split] = {}
        for panel in panels:
            refs = []
            def ask(key):
                need(key not in split_start,'cross-split cache')
                refs.append(key)
                if key not in seen:
                    v = fixture['stimuli'][key]
                    answer = request(key,v)
                    need(type(answer) is str and answer in (*v['menu'],'INVALID'),'invalid parsed word')
                    seen[key] = answer
                return seen[key]
            before = len(seen)
            if panel=='native':
                v = summary([trace(c,panel,ask) for c in cases])
            elif panel=='dialogue':
                v = dialogue({m:[trace(c,panel,ask,m) for c in cases] for m in MODES})
            else:
                v = headers({(m,a):pairs([trace(c,panel,ask,m,a) for c in cases]) for m in CONTEXT for a in ARMS})
            keys = list(dict.fromkeys(refs))
            subsets[split][panel] = {k:seen[k] for k in keys}
            report[split][panel] = dict(references=len(refs),distinct=len(keys),additional=len(seen)-before,score=v)
    report['distinct'] = len(seen)
    report['references'] = sum(report[s][p]['references'] for s in SPLITS for p in panels)
    report['shared_across_panels'] = sum(report[s][p]['distinct'] for s in SPLITS for p in panels)-len(seen)
    doc = dict(contract=FIXTURE,panels=list(panels),answers=[dict(question=k,answer=v) for k,v in seen.items()])
    report['transcript'] = digest(encode(doc))
    return report,doc,subsets


def recount(fixture,doc):
    need(type(doc) is dict and set(doc)=={'contract','panels','answers'} and doc['contract']==FIXTURE and
         type(doc['answers']) is list and type(doc['panels']) is list,'invalid transcript')
    rows = iter(doc['answers'])
    def get(k,v):
        x = next(rows,None)
        need(type(x) is dict and set(x)=={'question','answer'} and x['question']==k,'missing or misordered reply')
        return x['answer']
    report,rebuilt,subsets = evaluate(fixture,doc['panels'],get)
    need(doc==rebuilt,'duplicate or unreachable reply')
    return report,subsets


def run(fixture,archive,out,argv,timeout):
    need(argv and 0<timeout<=3600,'worker and transport timeout required')
    views = images(fixture,archive)
    out.mkdir()
    pending = out/'pending.json'
    timing = {}
    with worker(argv,timeout) as exchange:
        def send(k,v):
            # Never pass the lookup key, menu metadata, branch, label or sibling to the worker.
            line = payload(v['text'],views[pixel(v['views'])])
            save(pending,dict(question=k))
            start = time.perf_counter_ns()
            response = exchange(line)
            timing[k] = time.perf_counter_ns()-start
            word = parse_reply(response,k).strip().upper()
            if word not in v['menu']: word = 'INVALID'
            save(out/f'{len(timing):04d}.json',dict(question=k,answer=word,wait_ns=timing[k]))
            pending.unlink()
            return word
        report,doc,_ = evaluate(fixture,PANELS,send)
    save(out/'answers.json',doc)
    save(out/'transport.json',dict(calls=len(timing),host_wait_ns=timing))
    need(recount(fixture,doc)[0]==report and len(timing)==report['distinct'],'recount differs')
    save(out/'card.json',report)
    return report


def show(report):
    def f(r): return str(r['n'])+'/'+str(r['d'])
    print('Unique inputs:',report['distinct'],'| references:',report['references'],
          '| shared across panels:',report['shared_across_panels'])
    for split in SPLITS:
        data = report[split]
        if 'native' in data:
            x = data['native']['score']
            print(split,'| self-routed strict',f(x['all']['strict']),'| both releases',f(x['strict_both']))
        if 'dialogue' in data:
            x = data['dialogue']['score']
            print(split,'| fixed pickup, selective ASK',f(x['selective']),'| strict: clear, ambiguous, supplied',
                  *(f(x['columns'][k]['all']['strict']) for k in MODES))
        if 'headers' in data:
            x = data['headers']['score']
            print(split,'| fixed hand-back, appropriate in all six presentations',f(x['all_six']['appropriate_everywhere']))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    cmd = ap.add_subparsers(dest='op',required=True)
    cmd.add_parser('verify')
    start = cmd.add_parser('run')
    start.add_argument('archive',type=Path); start.add_argument('out',type=Path)
    start.add_argument('--timeout',type=float,default=300)
    start.add_argument('--worker',nargs=argparse.REMAINDER,required=True)
    score = cmd.add_parser('score')
    score.add_argument('answers',type=Path); score.add_argument('output',type=Path)
    args = ap.parse_args()
    fixture = load()
    if args.op=='verify':
        from locks277 import EXAMPLES
        for label,expected in EXAMPLES.items():
            doc = read(HERE/(label+'.json'),250000)
            result,_ = recount(fixture,doc)
            need(digest(encode(result))==expected,'changed example')
            print(label,'| independent historical evidence, do not combine scores')
            show(result)
    elif args.op=='score':
        result,_ = recount(fixture,read(args.answers,250000))
        save(args.output,result); show(result)
    else:
        show(run(fixture,args.archive,args.out,args.worker,args.timeout))


if __name__=='__main__':
    main()
