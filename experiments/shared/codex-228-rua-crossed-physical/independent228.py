"""Check crossed choices directly from the native ledgers, without importing experiment code."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLAN = '04aa3b54758e8e48bb482e6892eae22ffbc18a8b74c8ef5161791f055bf52880'


def need(ok):
    if not ok:
        raise ValueError('crossed physical record mismatch')


def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def get(path):
    return json.loads(path.read_bytes())


def archive(path,pin):
    data = gzip.decompress(path.read_bytes())
    need(hashlib.sha256(data).hexdigest()==pin)
    return json.loads(data)


def eligible(a,b,name):
    x,y = a['row'],b['row']
    s,t = x['physical'],y['physical']
    need(x['fault'] is False and y['fault'] is True and x['goal']==y['goal'] and x['init']==y['init'])
    if s['prefixes']['220']!=t['prefixes']['220'] or any(
            x['online']['decisions'][j]['reply']['query']!=y['online']['decisions'][j]['reply']['query'] for j in (0,1)):
        return False
    if t['changed']!=list(range(221,241)) or t['target_mask']!=3 or s['held']:
        return False
    if name=='tray' and (s['target_mask']!=0 or s['changed']):
        return False
    g = x['goal']
    expected = [('PUDDING','CHEESE')['ab'.index(g[0])],('PLATE','BASKET' if name=='living' else 'TRAY')['pr'.index(g[1])]]
    return all([q['reply']['choice'] for q in item['queries'][:2]]==expected
               for item in ([b] if name=='living' else [a,b]))


def movement(before,after):
    scope = set(range(len(before)))
    need(len(after)==len(before) and all(type(v) is bool for v in before+after))
    s,t = ({i for i in scope if labels[i]} for labels in (before,after))
    return dict(bound=len(s),crossed=len(t),loss=len(s-t),gain=len(t-s),both=len(s&t),neither=len(scope-s-t),pairs=len(scope))


def read_panel(plan,refs,name,split):
    branch,source,filename = (('codex-135-rua-physical-action-tree','codex-131-rua-living-hybrid','leaves') if name=='living'
                              else ('codex-179-rua-tray-recoverability','codex-176-rua-tray-hybrid','branches'))
    bank = HERE.parent/branch
    layout = get(bank/'freeze.json')
    need(digest(layout)==plan['parents'][name]['roster'])
    data = archive(bank/(filename+'.json.gz'),plan['parents'][name]['ledger'])
    full = archive(HERE.parent/source/'episodes.json.gz',refs['sources'][name])['records']
    active = [r for r in full if (r['row']['init']==0)==(split=='development')]
    if name=='living':
        ledger = {(j['init'],tuple(j['tools']),j['fault'],j['suffix']):leaf for j,leaf in zip(layout['jobs'],data,strict=True)}
        need(len(ledger)==len(data)==80)
    else:
        ledger = {v['primary']['key']:v for v in data}
        cases = {c['request']:c for c in layout['cases']}
        need(len(ledger)==len(data) and len(cases)==80)
    pairs = plan['panels'][name][split]
    need(len(pairs)*2==len(active))
    good,links,results = [],[],[]
    for i,key in enumerate(pairs):
        items = active[2*i:2*i+2]
        need(digest([r['row']['key'] for r in items])==key)
        if eligible(*items,name):
            good.append(i)
        refs_for_pair = []
        for j,item in enumerate(items):
            row = item['row']
            controls = [r['reply']['choice'] for r in item['queries'][:3]]
            words = [controls[2],items[1-j]['queries'][2]['reply']['choice']]
            goal = row['goal']
            options,marks = {},set()
            for word in ('RETRACT','RETRY'):
                if name=='living':
                    leaf = ledger[row['init'],tuple(controls[:2]),row['fault'],word]
                    body = leaf['physical']
                    need(leaf['replay']==digest([body,[v['opening'] for v in leaf['views']]]))
                    marks.add(body['requested_prefix'])
                    physical = dict(body['common'],**body['outcomes'][goal])
                else:
                    case = cases[row['key']]
                    cell = layout['cells'][case['actions'][word]]
                    need(case['goal']==cell['goal']==goal and case['selected']==controls[2])
                    if cell['origin']=='online':
                        record = full[cell['source']]['row']
                        physical = record['physical']
                        need(record['goal']==goal and digest(physical)==record['replay'])
                        marks.add(layout['pins'][record['key']]['prefix'])
                    else:
                        receipt = ledger[cell['motion']]
                        body = receipt['primary']
                        need(digest(body)==receipt['replay'])
                        marks.add(body['requested_prefix'])
                        physical = dict(body['common'],**body['outcomes'][goal])
                need(all(physical[k]==row['physical'][k] for k in ('prefixes','held','target_mask','changed')) and
                     physical['grip_blocks'][:12]==row['physical']['grip_blocks'][:12])
                options[word]=physical
            need(len(marks)==1 and digest(options[words[0]])==row['replay']==digest(row['physical']))
            refs_for_pair.append(dict(episode=row['key'],goal=goal,branch={w:digest(v) for w,v in options.items()}))
            comparison = []
            for w in words:
                process = options[w]['process']
                t = process['terminal']
                need(t['horizon']==280)
                comparison.append(dict(direct=w=='RETRY',strict=t['strict'],tolerant=process['quality']['tolerant'],
                                       other_run3=t['other_run3']))
            results.append(comparison)
        links.append(refs_for_pair)
    return links,good,results


def recount(split):
    plan = get(HERE/'plan.json')
    doc = get(HERE/(split+'.json'))
    refs = get(HERE.parent/'codex-227-rua-reply-routing'/'plan.json')
    need(digest(plan)==doc['plan']==PLAN and digest(refs)==plan['routing'] and doc['split']==split)
    for name in ('living','tray'):
        panel = doc['panels'][name]
        links,eligible_ids,rows = read_panel(plan,refs,name,split)
        need(panel['evidence']==digest(links) and panel['tail_ticks']==len(rows)*40)
        for k,label in enumerate(('bound','crossed')):
            need(panel['direct_ticks'][label]==20*sum(v[k]['direct'] for v in rows))
        for label,ids in [('scheduled',list(range(len(links)))),('opportunities',eligible_ids)]:
            g = panel['result'][label]
            need(len(ids)==g['pairs'] and g['both_strict']==movement(*[[rows[2*i][v]['strict'] and rows[2*i+1][v]['strict']
                                                                     for i in ids] for v in (0,1)]))
            for side,indices in [('all',(0,1)),('normal',(0,)),('interrupted',(1,))]:
                subset = [rows[2*i+j] for i in ids for j in indices]
                need(len(subset)==g[side]['n'])
                for metric in ('direct','strict','tolerant','other_run3'):
                    need(g[side][metric]==movement(*[[r[v][metric] for r in subset] for v in (0,1)]))
                need(sum(a['direct']!=b['direct'] for a,b in subset)==g[side]['changed']==len(indices)*g['changed_pairs'])
        print(name,'matched rows',len(rows),'eligible pairs',len(eligible_ids),panel['result']['scheduled']['all']['strict'])
    print(digest(doc))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('split',choices=('development','transfer'))
    recount(parser.parse_args().split)
