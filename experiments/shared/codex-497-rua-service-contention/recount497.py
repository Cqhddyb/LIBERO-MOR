"""Check service conflicts by intersecting peer occupations with the actual 280 deadlines."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
from vla_diag_rua_service_queue import read, need, digest, verify, canonical

SEAL = '09f26a036bd0ddd0d64007b76aa3cfa71e639e8b13035b695fbfb27d5ff940a6'
REPORT = 'd0511cdcec01adb802fdf6c2201aab6a304a1aa0a44bf9e6f5344694bfc81179'


def check(doc, result):
    observations = []
    for trial, card in zip(doc['arms'],result['arms'],strict=True):
        group = trial['instances']
        for i,(host,stats) in enumerate(zip(group,card['instances'],strict=True)):
            stamps = host['origin_ns']
            counted = set()
            active = set()
            for j,row in enumerate(host['trace']['rows']):
                active.update(range(row['first']+1, row['first']+1+row['count']))
            for t in sorted(set(range(1,281))-active):
                step = t*50_000_000
                wall = step + stamps
                for j,(r,c) in enumerate(zip(host['trace']['rows'],host['calls'])):
                    if not (r['upper'] <= step < r['answer']):
                        continue
                    kind = 'other'
                    for a,b,k in [('join','leave','sync'),('delay','resume','injected'),('invoke','reply','worker')]:
                        if c[a] <= wall < c[b]:
                            kind = k
                    if c['queued'] <= wall < c['acquired']:
                        owners = [(peer,n,g['slot']) for peer,v in enumerate(group) if peer != i
                                  for n,g in enumerate(v['calls']) if g['acquired'] <= wall < g['released']]
                        kind = 'queue_unconfirmed'
                        if len({slot for _,_,slot in owners})==trial['slots']:
                            kind = 'queue_busy'
                            observations.append([trial['slots'],i,j,t,owners])
                    counted.add((j,t,kind))
            need(280-len(active)==stats['holds'] and len(counted)==len(stats['deadlines']) and
                 counted==set(map(tuple,stats['deadlines'])), 'disagreement about a held deadline')
    return observations


if __name__=='__main__':
    raw = read(HERE/'receipt.json')
    need(digest(raw)==SEAL,'receipt drift')
    card = verify(raw)
    print(canonical(check(raw,card)))
    need(digest(card)==REPORT,'report drift')
    print(REPORT)
