"""Read only in the extracted audit kit: independently rejudge and count writer changes."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'kit'))
import pairs
import vla_diag_pair_host as host
import vla_diag_rua_pair_paths as paths
from pairs import digest, need

CARD = 'b48e6d8f015f958aa3d2cb303997dbfbac11324d487517c75cb741b810eac2f7'
PINS = {'pilot':'33892dea6e36e88180ebd082927b8c60ae90e4c8fcd263f24bdc5269d9cc7b14',
        'rest':'5db22ad66a6a773d78e5fff34bc11be089bc4bc8c2831dbdc2e35d65feffc4b7'}


def verify():
    card = pairs.read(ROOT/'card.json')
    need(digest(card)==CARD,'different example')
    cat = pairs.load(host.CATALOG)
    starts = {s['id']:s for s in cat['starts']}
    rows = {a:[] for a in paths.ARMS}
    for (phase,seal),pins in zip(PINS.items(),card['sources'],strict=True):
        data = json.loads(gzip.decompress((ROOT/(phase+'.json.gz')).read_bytes()))
        need(digest(data)==seal,'wrong sealed example')
        for arm in rows:
            e = data[arm]
            need(pins[arm]==dict(plan=e['plan'],seal=digest(e)),'unexpected experiment')
            ledger = e['ledger']
            reg = ledger['registration']
            ids = [j['pair'] for j in reg['jobs'][::2]]
            report = pairs.score(cat,card['actors'][arm],ids,digest(reg),ledger,digest(ledger))
            for rec,tr,r in zip(ledger['records'],e['traces'],report['rows'],strict=True):
                s = starts[r['pair']]
                actor = dict(chunk=20,skill=None if arm=='direct' else 'fixed')
                counts = host.audit(s,actor,rec,tr)
                blocks = tr['blocks']
                need([b['writer'] for b in blocks] == (['direct']*14 if arm=='direct' else
                    ['skill']*10+['direct']*4), 'wrong permission schedule')
                # Independent of the dashboard's grant-based accounting: count actual adjacent writers.
                for k,b in enumerate(blocks):
                    if b['writer']!='skill':
                        continue
                    touching = int(bool(rec['signals'][(k+1)*20-1][12]))
                    counts['returns_touching'] = counts.get('returns_touching',0)+touching
                    if blocks[k+1]['writer']=='direct':
                        counts['takeovers'] = 1+counts.get('takeovers',0)
                        counts['takeovers_touching'] = counts.get('takeovers_touching',0)+touching
                    else:
                        counts['redelegations'] = 1+counts.get('redelegations',0)
                counts.update({k:int(r['assigned'][k]) for k in ('strict','released20','low_impact','relation20')})
                counts.update(opposite=int(r['swapped_read_only']['strict']),lost=int(r['assigned']['lost_at_end']))
                rows[arm].append(((r['pair'],r['side']),tr,rec['signals'],counts))
    m = card['axes']['reference']
    for arm,records in rows.items():
        need(len(records)==len({r[0] for r in records})==m['requests'],'duplicate request')
        total = Counter()
        for r in records:
            total.update(r[-1])
        need(total==Counter(m[arm]),'different audit totals')
    for x,y in zip(rows['direct'],rows['hybrid'],strict=True):
        need(x[0]==y[0] and x[2]==y[2] and all(x[1][f]==y[1][f] for f in ('screen','states','commands','raw'))
             and all((a['packet'],a['applied'])==(b['packet'],b['applied'])
                     for a,b in zip(x[1]['blocks'],y[1]['blocks'],strict=True)), 'unmatched paths')
    for name,raw in paths.outputs(card).items():
        need((ROOT/name).read_bytes()==raw, 'edited file: '+name)
    print('Verified',m['requests'],'paired requests;',m['hybrid']['returned'],'returns;',
          m['hybrid']['takeovers'],'actual skill-to-direct transitions;',m['hybrid']['takeovers_touching'],
          'in contact. No simulation or inference was run.')


if __name__=='__main__':
    verify()
