"""Independent re-count from receipts and physical rows, without the runner or the primary grader."""
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent/'codex-498-atlas-drawer-excursion'
sys.path.insert(0,str(BASE))
from audit498 import judge, pin, require


def load(folder, name):
    buf = (folder/name).read_bytes()
    return json.loads(gzip.decompress(buf) if name.endswith('.gz') else buf)


def audit(report):
    plan = load(HERE,'plan.json')
    require(report['plan'] == pin(plan) == 'db5602a5108ead599a84286c74389c68900a50dec6a0317a0377137ed512d2b6')
    catalog = load(BASE,'drawer_catalog.json.gz')
    require(pin(catalog) == '1e60ce4c264d2215d9578e5f7dcd74b742e477de63e544e11c68f3cdb945c5bf')
    starts = {x['index']:x for x in catalog['starts']}
    units = []
    for phase, count, ref in zip(('pilot','rest'),(10,50),report['reports'],strict=True):
        doc = load(HERE,phase+'.json.gz')
        seal = load(HERE,phase+'.seal.json')
        grant = load(HERE,phase+'.release.json')
        require(len(doc['units']) == count and seal == dict(report=ref,evidence=pin(doc)) and
                doc['ticket'] == pin(grant) and grant['plan'] == pin(plan) and
                grant['jobs'] == pin(plan['jobs'][len(units):len(units)+count]))
        units.extend(doc['units'])
    cells, shared, seen = {}, {}, set()
    for j, u, row in zip(plan['jobs'],units,report['rows'],strict=True):
        i, old, mode, lag = j['index'],j['old'],j['rx']['mode'],j['rx']['lag']
        key = i,old,mode,lag
        require(key == (row['index'],row['old_id'],row['mode'],row['lag']) and key not in cells)
        a = starts[i]
        start = a['screen']['start']['q_um']
        m = u['motion']
        require(pin(m) == u['replayed'] and m['sim_us'] == 14000000 and m['key'] == j['key'] and
                pin(a['screen']) == u['screen'] and pin(a['screen']['start']) == m['start'] and
                m['commands'] not in seen and m['commands'] != j['rx']['source'])
        seen.add(m['commands'])
        w = u['window']
        require(w['after'] == w['ack_after'] == 127 and w['stop'] == 148 and w['old_epoch'] == 0 and
                len(w['pending']) == 20 and len(w['received']) == 21)
        require(shared.setdefault((i,old),(m['prefix'],w['pending'])) == (m['prefix'],w['pending']))
        slots = {'direct':[], 'skill':[], 'hold':[]}
        for t, (tick, source, epoch, code) in enumerate(w['received'],128):
            want = 'direct' if t>=128+lag else ('skill' if mode=='stale' else 'hold')
            require(t==tick and source==want and epoch=={'direct':1,'skill':0,'hold':None}[source])
            if source == 'skill':
                require(w['pending'][t-128] == code)
            slots[source].append(t)
        first = min(slots['direct'])
        clock = row['clock']
        require(clock['stale_ticks']==slots['skill'] and clock['hold_ticks']==slots['hold'] and
                clock['stale_after_ack']==len(slots['skill']) and clock['first_direct']==first)
        signals = m['signals']
        cut = 127+len(slots['skill'])
        require(signals[:cut] == a['controls'][old][:cut])
        old_goal = (1+old)*40000
        updated = 120000-old_goal
        g = judge(start,updated,signals)
        require(g == row['updated'] and judge(start,old_goal,signals)==row['old'])
        lost = max(r[0] for r in signals[:first-1])-start[0] > updated+12000
        require(lost == row['peak_already_lost'] and row['before_direct_um'] == signals[first-2][0]-start[0])
        cells[key] = (g['strict'],g['low_impact'],lost,len(slots['skill']),g['returned20'])
    s = report['summary']
    require(len(seen) == len(cells) == s['all']['n'] == 60 and len(shared) == s['sites'] == 12)
    for mode, lag in (('direct',0),('hold',10),('hold',20),('stale',10),('stale',20)):
        table = s['conditions'][mode+str(lag)]
        for k,field in enumerate(('strict','low_impact','too_late','leaked_ticks','returned20')):
            values = [sum(cells[i,d,mode,lag][k] for i in starts) for d in (0,1)]
            require(values == [table['increase'][field],table['decrease'][field]] and table['all'][field]==sum(values))
            if k <= 1:
                require(table['both'][field] == sum(cells[i,0,mode,lag][k] and cells[i,1,mode,lag][k] for i in starts))
    for lag in (10,20):
        yes = [{(i,d) for i,d in shared if cells[i,d,m,lag][0]} for m in ('hold','stale')]
        l,r = yes
        require(s['paired'][str(lag)]['counts'] == dict(both=len(l&r),neither=12-len(l|r),
                hold_only=len(l-r),stale_only=len(r-l)))
    return len(cells)


if __name__ == '__main__':
    require(len(sys.argv) == 2)
    doc = json.loads(Path(sys.argv[1]).read_bytes())
    print('verified',audit(doc),'trials',pin(doc))
