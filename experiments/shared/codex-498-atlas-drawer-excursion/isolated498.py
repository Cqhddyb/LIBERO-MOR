"""Read the interrupted transfer and its five isolated, original group identities. No simulation."""
from pathlib import Path
import gzip
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import audit498
import panel498 as panel
from panel498 import canonical, digest, need, read, source, task, valid

ORIGINAL = '96809840abc9750d9c364b4361cf07fce5c696133c92c14ee9f4d135bb2b3900'
REMAINING = (3, 4, 5, 6, 7)
REJECT = 'pre-camera-handover-refused'
REPLAY = 'measured-and-replayed'
SKIP = 'unissued-same-start'


def release(p):
    parent = panel.permit(p, 'transfer')
    need(parent == read(HERE/'transfer.release.json') and digest(parent) == ORIGINAL and
         parent['groups'] == [2, *REMAINING], 'wrong transfer')
    return dict(parent=ORIGINAL, interrupted=p['groups'][2]['keys'][0],
                groups=[dict(index=i, keys=p['groups'][i]['keys']) for i in REMAINING],
                sources={f: source(HERE/f) for f in ('isolated498.py', 'run_isolated498.py', 'audit498.py')})


def rejected(spec):
    return dict(index=spec['index'], rejected=spec['keys'][0], bddl=spec['bddl'][0],
                gate='Drawer.__init__:80', reason='unstable or invalid handover')


def completed(spec, units):
    """Reapply the frozen panel checks to exactly one complete group; no partial scores."""
    need(type(units) is list and len(units) == 3, 'incomplete group')
    screens, commands, rows = set(), set(), []
    for j, (key, u) in enumerate(zip(spec['keys'], units, strict=True)):
        need(set(u) == {'motion', 'screen', 'wall_ns', 'replay_ns', 'replayed'}, 'unexpected record')
        m, f = u['motion'], u['screen']
        s = f['start']
        need(set(m) == {'key','start','bddl','sim_us','commands','states','raw','signals'} and
             set(f) == {'start','mask','pixels','rgb'} and set(s) == {'q_um','reset','end','fixture','proprio',
             'drawer_drift_um','butter_drift_um'}, 'unexpected motion or start field')
        need(m['key'] == key and m['bddl'] == spec['bddl'][int(j == 1)] and m['start'] == digest(s) and
             type(m['sim_us']) is int and m['sim_us'] == 14_000_000 and u['replayed'] == digest(m) and
             all(type(u[k]) is int and 0 < u[k] < task.WALL for k in ('wall_ns','replay_ns')) and
             all(type(s[k]) is int and 0 <= s[k] <= n for k,n in [('drawer_drift_um',1000),('butter_drift_um',2000)])
             and set(f['rgb']) == {'agentview','robot0_eye_in_hand'} and len(f['pixels']) == 3 and
             all(type(x) is int and 0 <= x <= 65536 for x in f['pixels']) and
             all(valid(x) for x in (f['mask'], *f['rgb'].values(), s['reset'], s['end'], s['fixture'],
                 s['proprio'], m['commands'], m['states'], m['raw'])), 'invalid motion, replay or screen')
        screens.add(digest(f))
        commands.add(m['commands'])
        grades = [task.score(s['q_um'], c, m['signals']) for c in range(2)]
        need(sum(g['low_impact'] for g in grades) <= 1 and all(
            canonical(g) == canonical(audit498.judge(s['q_um'], distance, m['signals']))
            for g, distance in zip(grades, (40000,80000), strict=True)), 'independent stroke recount')
        rows.append(dict(arm=panel.ARMS[j], grades=grades))
    need(len(screens) == 1 and len(commands) == 3, 'different screens or repeated controls')
    reasons = [] if f['pixels'][0] >= 64 and f['pixels'][1] >= 32 else ['visibility']
    for j, row in enumerate(rows):
        grades = row['grades']
        if [g['strict'] for g in grades] != [j == 0, j == 1] or (j == 2 and any(g['low_impact'] for g in grades)):
            reasons.append(row['arm'])
    return dict(index=spec['index'], screen=f, rows=rows, eligible=not reasons, excluded=reasons)


def assess(p, ticket, doc):
    need(set(doc) == {'release','groups'} and doc['release'] == digest(ticket) and type(doc['groups']) is list,
         'wrong receipt')
    groups, ledger = [], []
    for i, item in zip([2, *REMAINING], doc['groups'], strict=True):
        spec = p['groups'][i]
        if canonical(item) == canonical(rejected(spec)):
            status = [REJECT, SKIP, SKIP]
            group = dict(index=i, eligible=False, excluded=[REJECT], rows=[])
        else:
            need(i != 2 and set(item) == {'index','units'} and type(item['index']) is int and item['index'] == i,
                 'replaced or reordered group')
            group = completed(spec, item['units'])
            status = [REPLAY]*3
        groups.append(group)
        ledger.extend(dict(index=i, key=k, arm=a, status=t) for k, a, t in
                      zip(spec['keys'], panel.ARMS, status, strict=True))
    counts = {s:sum(k['status'] == s for k in ledger) for s in (REJECT, SKIP, REPLAY)}
    need(len({x['key'] for x in ledger}) == 18 and counts[REJECT] * 2 == counts[SKIP], 'lost keys')
    return dict(phase='interrupted-transfer-with-isolation', original_closed=False, policy_score=None,
                groups=groups, ledger=ledger, counts=counts, ticks=280*counts[REPLAY],
                eligible=sum(g['eligible'] for g in groups))


def check():
    p = panel.locked()
    ticket = release(p)
    need(read(HERE/'isolated.release.json') == ticket, 'wrong sidecar')
    raw = gzip.decompress((HERE/'isolated.json.gz').read_bytes())
    doc = json.loads(raw)
    need(raw == (canonical(doc)+'\n').encode('ascii'), 'noncanonical evidence')
    report = assess(p, ticket, doc)
    need(read(HERE/'isolated.seal.json') == dict(evidence=digest(doc), report=digest(report)), 'wrong seal')
    return report


if __name__ == '__main__':
    report = check()
    print('transfer', report['counts'], 'eligible', report['eligible'], 'of 6', digest(report))
    for g in report['groups']:
        print(g['index'], g['excluded'], [(r['arm'],r['grades'][int(j==1)]['peak_um'],
              r['grades'][int(j==1)]['longest_dwell'],[x['strict'] for x in r['grades']])
              for j,r in enumerate(g['rows'])])
