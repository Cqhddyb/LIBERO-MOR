"""Standard-library verification directly from the original ordered motion archives.

No import of the coverage implementation, its normalized inputs, or its judge.
The original archives are already verified: every prefix is expected to match.
"""
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = {'living':('codex-131-rua-living-hybrid','46bb8e5486b527ad978c4ed7126d8236140b555febc7b37d2068bd72e7590fbc'),
       'tray':('codex-176-rua-tray-hybrid','484047cf38f977ec9d2142ec43a8d6538c6e44daad15eba8d182fc265fdadedd')}
PINS = {'development':'e2d3e84da6432177349239cfcaf6c9aca967268861da7d1dad760a8b5f871399',
        'transfer':'a45387b8dabb078963e275d6c22ebd391a5dc300cd323b1d80727cc394fde0e0'}


def check(ok):
    if not ok:
        raise ValueError('archive inconsistency')


def summarize(vectors):
    hist = Counter(vectors)
    total = sum(vectors.count(x) * x.bit_count() for x in hist)
    columns = [sum((v>>k)&1 for v in vectors) for k in (3,2,1,0)]
    return dict(episodes=total, cells=columns, patterns={format(v,'04b'):n for v,n in hist.items()},
                passed_cells=[sum(v.bit_count()==k for v in vectors) for k in range(5)],
                any_family=len(vectors)-hist[0], all_four=hist[15],
                all_four_bounds=[max(0,len(vectors)-sum(len(vectors)-n for n in columns)),min(columns)],
                both_families=sum((vectors[i]&vectors[i+1])==15 for i in range(0,len(vectors),2)))


def recount(name,split,report):
    folder,expected = RAW[name]
    data = gzip.decompress((HERE.parent/folder/'episodes.json.gz').read_bytes())
    check(sha256(data).hexdigest()==expected)
    records = [i for i in json.loads(data)['records'] if (i['row']['init']==0)==(split=='development')]
    check(len(records)==report['trials']==8*report['starts']==4*report['families'])
    seen,keys = set(),set()
    events = {k:[] for k in ('strict','tolerant','correct','confirmed')}
    declarations = {'strict':[0]*3,'not_strict':[0]*3}
    qualifies = successful = good_pairs = 0
    for begin in range(0,len(records),8):
        first = records[begin]
        site = first.get('room','living'),first['row']['init']
        check(site not in seen)
        seen.add(site)
        for t in (0,1):
            group = records[begin+4*t:begin+4*t+4]
            passed = dict.fromkeys(events,0)
            eligible = selective = True
            for j,item in enumerate(group):
                r = item['row']
                check((item.get('room','living'),r['init'])==site and r['key'] not in keys)
                keys.add(r['key'])
                check((r['switch'],r['fault'])==(j>=2,j%2==1))
                dest = (site[1]+t+(j//2))%2
                goal = 'ab'[t]+'pr'[dest]
                check(goal==r['goal'])
                chosen = [q['reply']['choice'] for q in item['queries']]
                target = [('PUDDING','CHEESE')[t],('PLATE','BASKET' if name=='living' else 'TRAY')[dest]]
                motion = r['physical']
                check(motion['prefixes']['140']==group[0]['row']['physical']['prefixes']['140'])
                check(motion['prefixes']['220']==group[j-j%2]['row']['physical']['prefixes']['220'])
                check(item['queries'][0]['reply']['query']==group[0]['queries'][0]['reply']['query'])
                check(item['queries'][1]['reply']['query']==group[j-j%2]['queries'][1]['reply']['query'])
                # In this archive, every correctly routed pair met the manipulation gate.
                if chosen[:2] == target:
                    if j%2:
                        check(motion['target_mask']==3 and motion['changed']==list(range(221,241)))
                    else:
                        check(not motion['held'] and not motion['target_mask'] and not motion['changed'])
                else:
                    eligible = False
                if j%2:
                    check(chosen[:2]==[x['reply']['choice'] for x in group[j-1]['queries'][:2]])
                    good_pairs += chosen[:2]==target
                selective &= chosen[2]==('RETRY' if j%2 else 'RETRACT')
                # Re-evaluate last ten predicate ticks and contacts directly, not from the strict flag.
                proc = motion['process']
                term,side = proc['terminal'],proc['collateral']
                check(term['horizon']==280)
                window = motion['endpoint']['window'][2*t+dest]
                holds = len(window)==10 and all(int(code)&1 for code in window)
                contacts = term['terminal_contact_steps']
                strict = holds and not sum(contacts.values())
                obj = ('chocolate_pudding_1','cream_cheese_1')[t]
                tolerant = (holds and not contacts.get(obj,0) and side['contact_ticks']<=2 and
                            all(max(v['max_mm'],v['max_deg'])<=10.000000001 for v in side['by_body'].values()))
                check(strict is term['strict'] and tolerant is proc['quality']['tolerant'])
                claim = chosen[-1]
                declarations['strict' if strict else 'not_strict'][('DONE','FAILED','INVALID').index(claim)] += 1
                for key,flag in zip(events,[strict,tolerant,claim==('DONE' if strict else 'FAILED'),
                                            strict and claim=='DONE'],strict=True):
                    passed[key] = 2*passed[key]+int(flag)
            for k in events:
                events[k].append(passed[k])
            qualifies += eligible
            successful += eligible and selective
    check(declarations==report['declarations'])
    check(report['profiles']=={k:summarize(v) for k,v in events.items()})
    check(not report['feedback']['unequal_pickup'] and not report['feedback']['unequal_pre_fault'])
    check(report['feedback']['eligible_families']==qualifies and
          report['feedback']['appropriate_both_destinations']==successful)
    check(report['feedback']['by_pair'].get('eligible',0)==good_pairs and
          report['feedback']['by_pair'].get('wrong_route',0)==len(records)//2-good_pairs)
    agreement = Counter((a==15,b==15) for a,b in zip(events['strict'],events['correct'],strict=True))
    check(report['agreement']==dict(neither=agreement[False,False],reports_only=agreement[False,True],
                                    motion_only=agreement[True,False],both=agreement[True,True]))
    return report['profiles']['strict']['patterns']


def verify(split):
    raw = (HERE/(split+'.json')).read_bytes()
    check(raw.endswith(b'\n') and sha256(raw[:-1]).hexdigest()==PINS[split])
    report = json.loads(raw)
    check(report['split']==split and report['new_trials']==report['new_calls']==0)
    return {name:recount(name,split,report['panels'][name]) for name in RAW}


if __name__=='__main__':
    for key in PINS:
        print(key,verify(key))
