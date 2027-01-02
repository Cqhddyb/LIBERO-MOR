"""Public projection of a private wire-only control panel. No physics or policy claims."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import transport493 as tx
from transport493 import adapter, digest, sha, canonical, read, need, HERE
import vla_diag_rua_wire_check as api

PLAN = 'a836df81af3ef08cb88f014a7b9bbd155a447266f5c88ceb131eea42c341cd52'


def project(store):
    spec,g,tapes = tx.design(store)
    need(digest(spec) == PLAN and spec == read(HERE/'plan.json'), 'wrong registration')
    items = []
    for pos in range(0,len(spec['jobs']),3):
        jobs = spec['jobs'][pos:pos+3]
        i,r = jobs[0]['index'],jobs[0]['role']
        raw = tx.base.skill(store,g[i]['units'][r])
        item = dict(index=i,role=r)
        for k,packet in zip(adapter.MODES,[raw]+[tapes[j['key']] for j in jobs],strict=True):
            item[k] = api.diagnose(raw,packet,first=125,stop=195,width=10)
            try:
                api.diagnose(raw,packet[:-28],first=125,stop=195,width=10)
            except ValueError:
                pass
            else:
                raise ValueError('accepted a truncated tape')
        changed = bytearray(raw)
        changed[-1] ^= 128  # Only the sign bit of the last gripper channel.
        need(sum(a!=b for a,b in zip(changed,raw,strict=True))==1,'not a single byte')
        item['grip'] = api.diagnose(raw,bytes(changed),first=125,stop=195,width=10)
        items.append(item)
    return dict(plan=PLAN,items=items)


def summarize(data):
    plan,groups,_ = tx.design()
    need(digest(plan) == data['plan'] == PLAN and set(data) == {'plan','items'} and len(data['items'])==16,
         'wrong control panel')
    results = {}
    for k in (*adapter.MODES,'grip'):
        stats = {axis:dict(samples=0,nonzero=0,erased=0,reversed=0,max_partial_sum=0.,max_whole_sum=0.,
                           requests_erased=0,requests_reversed=0) for axis in ('x','y')}
        counts = dict(unique=0,ambiguous=0,none=0,exact=0,off_target=0)
        for n,item in enumerate(data['items']):
            j = plan['jobs'][3*n]
            i,r = j['index'],j['role']
            q = item[k]
            need((item['index'],item['role']) == (i,r) and
                 q['sent'] == j['proof']['source'] == groups[i]['units'][r]['motion']['commands'] and
                 (q['ticks'],q['first'],q['stop'],q['width']) == (280,125,195,10) and
                 q['bit_exact'] is (q['received']==q['sent']), 'misaligned receipt')
            if k=='grip':
                need(q['off_target_changes']==q['changed_scalars']==1 and q['first_difference']==[279,6]
                     and q['consistent_with']==[] and q['identification']=='none','unrecognized corruption accepted')
            else:
                pin = q['sent'] if k=='native' else plan['jobs'][3*n+tx.MODES.index(k)]['proof']['delivered']
                need(q['received']==pin and q['consistent_with']==[k] and q['identification']=='unique' and
                     q['off_target_changes']==0, 'not a disjoint treatment')
            counts[q['identification']] += 1
            counts['exact'] += q['bit_exact']
            counts['off_target'] += q['off_target_changes']>0
            for axis,d in stats.items():
                part = q['axes'][axis]
                need(part['samples']==70 and 0 <= part['erased']+part['reversed'] <= part['nonzero'] <= 70
                     and 0 <= part['max_whole_sum'] <= part['max_partial_sum'] <= 20, 'impossible evidence')
                for name in ('samples','nonzero','erased','reversed'):
                    d[name] += part[name]
                for name in ('erased','reversed'):
                    d['requests_'+name] += part[name]>0
                for name in ('max_partial_sum','max_whole_sum'):
                    d[name] = max(d[name],part[name])
        results[k] = dict(counts=counts,axes=stats)
    return dict(panel='carry-wire',wire=digest(data),n=16,executed_new_paths=0,
                note='Archived native commands and in-memory adapter controls only; no new physical score.',
                modes=results)


def text_card(report):
    lines = [report['note'],'mode | uniquely matched | no match | off-target | XY nonzero to zero | reversed | max partial / whole block error']
    for k in (*adapter.MODES,'grip'):
        a = report['modes'][k]
        c = a['counts']
        x,y = a['axes'].values()
        lines.append('{} | {} | {} | {} | {}/{} | {} | {:.7g} / {:.7g}'.format(k,c['unique'],c['none'],c['off_target'],
            x['erased']+y['erased'],x['nonzero']+y['nonzero'],x['reversed']+y['reversed'],
            max(x['max_partial_sum'],y['max_partial_sum']),max(x['max_whole_sum'],y['max_whole_sum'])))
    return '\n'.join(lines)


def example():
    data = read(HERE/'wire.json')
    need(digest(data)=='ba11d87fcbd7e20fab1b88ef6595b88026deb1317742ab9e3335022eea1abb45', 'wire records drifted')
    out = summarize(data)
    need(canonical(out)==canonical(read(HERE/'wire-summary.json')) and
         digest(out)=='7a61eaa2e8dd36c479385a160cbbdc46ca6ced184f6f51bac2efbd666fcac4f8','report drift')
    return out


if __name__=='__main__':
    print(text_card(example()))
