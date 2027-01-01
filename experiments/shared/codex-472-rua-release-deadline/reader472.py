"""Audit a frozen pair of control continuations under a common measured response deadline."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import deadline472 as d
import vla_diag_rua_reply_margin as margin
from deadline472 import canonical, digest, source, read, need, host, progress

PLAN = '4b81d659d6943e424a3d32a1f3c9be9d9729758481c750a557a69ca7765f4c99'
RUNNER = 'f40140d05c20307bc39c7bc834356da40e15fdcc9e8991b6e3e986da9c2fd1ee'
SEAL = '4aec569ea7b10922ce6a145653b98d3ff264f56e550e5e73998446193d7dfb27'
MODES = d.clock.MODES
BRANCHES = ('selected','opposite')


def witness(entry, unit, cell):
    row, scene, jobs, originals = cell
    motion, parts, proof = unit['motion'], unit['blocks'], unit['replay']
    ref, h = originals[entry['arm']], row['end']
    need(set(unit)=={'motion','blocks','replay','elapsed_ns'} and
         set(proof)=={'attested','replayed','replay_ns'} and
         set(motion)=={'commands','key','start','raw','states','signals','sim_us','delivered'}, 'receipt schema')
    need(motion['start']==entry['start']==digest(scene['screen']['start']) and
         motion['commands']==entry['change']['commands'] and motion['key']==entry['key']==
         digest([motion['start'],motion['commands']]) and motion['sim_us']==14000000 and
         all(type(z) is int and 0<z<d.v.task.WALL_NS for z in (proof['replay_ns'],unit['elapsed_ns'])),
         'wrong physical owner, clock or control')
    need(len(parts)==28 and len(motion['signals'])==280 and
         all(set(b)=={'applied','axes','grip','state','contacts'} and all(map(d.v.valid,b.values())) for b in parts)
         and all(d.v.valid(motion[k]) for k in ('raw','states')) and
         motion['delivered']==[b['applied'] for b in parts] and digest(motion['delivered'])==entry['blocks'],
         'incomplete delivery')
    need(proof['replayed']==digest(motion) and proof['attested']==digest([digest(motion),parts]), 'replay mismatch')
    need(motion['signals'][:h]==ref['record']['signals'][:h] and parts[:h//10]==ref['blocks'][:h//10],
         'the intervention changed the original prefix')
    return dict(signals=motion['signals'], states=motion['states'], raw=motion['raw'],
                commands=motion['commands'], blocks=parts)


def baseline(u):
    return dict(signals=u['record']['signals'], blocks=u['blocks'],
                **{k:u['trace'][k] for k in ('states','raw','commands')})


def grade(trace, role):
    signals = trace['signals']
    x = host.judge(signals,role)
    y = progress.milestones(x,host.judge(signals,role ^ 2))
    return dict(strict=x['strict'], tolerant=x['tolerant'], nominal20=x['nominal20'],
                lowered=x['first_lowered'] is not None, high_loss=x['high_loss_ticks']>0,
                first_missing=y['first_missing'], final_window=x['final20'])


def contrast(row, paths, w):
    left,right = paths
    role = row['role']
    remaining = w['remaining']
    k = 280-remaining
    need(left['signals'][:k]==right['signals'][:k] and left['blocks'][:k//10]==right['blocks'][:k//10],
         'paths differ before the reply')
    delivered = left['commands']!=right['commands']
    need(delivered==(remaining>0), 'unregistered tape alias')
    intervals = {}
    for attr,field in [('states','state'),('raw','contacts')]:
        idx = next((i for i,(a,b) in enumerate(zip(left['blocks'],right['blocks'],strict=True)) if a[field]!=b[field]),None)
        need((idx is None)==(left[attr]==right[attr]), 'global and partial commitments disagree')
        intervals[field] = None if idx is None else [10*idx+1,10*idx+10]
    first = next((i for i,(a,b) in enumerate(zip(left['signals'],right['signals'],strict=True),1) if a!=b),None)
    changed = any(intervals.values()) or first is not None
    need(delivered or not changed, 'identical commands, inconsistent physics')
    a,b = (grade(trace,role) for trace in paths)
    flags = (a['strict'],b['strict'])
    need(flags[0]==flags[1] or first is not None, 'strict changed without judge evidence')
    label = {(True,False):'selected_only',(False,True):'opposite_only',(False,False):'neither',(True,True):'both'}[flags]
    return dict(start=row['start'],role=role,handoff=row['end'],**{k:w[k] for k in
                ('mode','roundtrip_ns','required','charged','remaining','first_response')},
                distinct_commands=delivered,different_physics=changed,first_signal_difference=first,
                first_different_window=intervals,strict_split=flags[0]!=flags[1],strict_pair=label if remaining else 'not_applied',selected=a,opposite=b)


def summarize(rows):
    need(len(rows)==len({(r['start'],r['role']) for r in rows})==16 and
         len({(r['mode'],r['handoff']) for r in rows})==1, 'not a complete stratum')
    def bounds(k):
        return [min(r[k] for r in rows),max(r[k] for r in rows)]
    def deliveries(arm):
        return dict(**{k:sum(r[arm][k] for r in rows) for k in
                    ('strict','tolerant','nominal20','lowered','high_loss','final_window')},
                    first_missing=dict(Counter(r[arm]['first_missing'] for r in rows)))
    used = [r for r in rows if r['remaining']]
    labels = ('selected_only','opposite_only','both','neither')
    need(all((r['strict_pair']=='not_applied')==(r['remaining']==0) for r in rows), 'censored choice')
    counts = {k:sum(r['strict_pair']==k for r in used) for k in labels}
    split = counts['selected_only']+counts['opposite_only']
    stages = [len(rows),len(used),sum(r['distinct_commands'] for r in rows),
              sum(r['different_physics'] for r in rows),sum(r['first_signal_difference'] is not None for r in rows),split]
    need(stages==sorted(stages,reverse=True) and sum(counts.values())==len(used), 'opportunity nesting')
    return dict(zip(('decisions','response_fits','distinct_commands','different_physics','different_signals',
                     'strict_split'),stages), exhausted=len(rows)-len(used), delivered_pairs=counts,
                selected_on_opportunities=progress.ratio(counts['selected_only'],split),
                eligible_split=progress.ratio(split,len(used)), required=bounds('required'),charged=bounds('charged'),
                remaining=bounds('remaining'),selected=deliveries('selected'),opposite=deliveries('opposite'))


def compare(plan,data):
    need(digest(plan)==PLAN and source(HERE/'run472.py')==RUNNER and data['plan']==PLAN and
         set(data)=={'plan','units'} and len(data['units'])==len(plan['entries'])==112,'wrong inputs')
    cells = d.originals()
    d.verify(plan,cells)
    by_key = {e['key']:witness(e,u,cells[e['cell']]) for e,u in zip(plan['entries'],data['units'],strict=True)}
    need(len(by_key)==112,'duplicate physical unit')
    rows = []
    for index,(row,_,_,units) in enumerate(cells):
        w = d.clock.schedule(280,row['end'],row['roundtrip_ns'],'lockstep')
        base = contrast(row,[baseline(u) for u in units],w)
        need(all(base[arm][k]==row[original][k] for arm,original in zip(BRANCHES,d.v.MODES,strict=True)
                 for k in ('strict','tolerant','nominal20')), 'changed baseline')
        rows.append(base)
        for rec in plan['records'][index*2:index*2+2]:
            rows.append(contrast(row,[by_key[k] for k in rec['keys']],rec['schedule']))
    summary = {str(end):{mode:summarize([r for r in rows if r['handoff']==end and r['mode']==mode])
                         for mode in MODES} for end in (150,210)}
    clocks = {str(end):margin.summarize([x for x,*_ in cells if x['end']==end],280,end) for end in (150,210)}
    frozen = read(HERE/'clocks.json')
    need(digest(frozen)=='6ac950ce7f16e5cad0055b12cdd059ebe834e087b831ff7389410a84a9be4143' and
         frozen['clocks']==clocks, 'different reference clocks')
    return dict(panel='release-deadline',clocks=clocks, plan=PLAN, seal=digest(data), reference=d.prior.REPORT,
                starts=4, requests=16, decisions=32, archived_executions=64, logical_interventions=128,
                new_executions=len(by_key), independent_replays=len(by_key), new_model_requests=0,
                online_pace=None, participant_score=None, summary=summary, rows=rows)


def example():
    raw = gzip.decompress((HERE/'treatments.json.gz').read_bytes())
    data = json.loads(raw)
    need((canonical(data)+'\n').encode('ascii')==raw and digest(data)==SEAL, 'unknown deadline evidence')
    return compare(read(HERE/'plan.json'),data)


def text_card(card):
    need(card['panel']=='release-deadline','wrong panel')
    lines = ['One common wait for both measured continuations | 4 starts x 4 instructions x 2 handoffs',
             'Fixed suffix, not online inference or a new policy score. Original time / 4 is hypothetical.',
             'Handoff | Budget | Reply fits | Commands differ | Physics differs | Strict splits | Selected wins / splits | Strict selected / opposite']
    for end in ('150','210'):
        for mode in MODES:
            g = card['summary'][end][mode]
            chances = g['selected_on_opportunities']
            fraction = f"{chances['count']}/{chances['eligible']}" if chances['eligible'] else 'n/a'
            lines.append(f'{end} | {mode:8} | '+ ' | '.join(f'{g[k]}/16' for k in
                   ('response_fits','distinct_commands','different_physics','strict_split')) +
                   f" | {fraction} | {g['selected']['strict']}/16 vs {g['opposite']['strict']}/16")
    for end,x in card['clocks'].items():
        c = x['first_miss']['1']
        lines.append(f"{end}: first deadline miss / 16: generation {c['generation']}, exchange {c['exchange']}, callback {c['callback']}, fits {c['fits']}")
    lines.append('Count no room for a reply separately, never as a wrong decision. Seal: '+card['seal'])
    return '\n'.join(lines)


if __name__ == '__main__':
    card = example()
    need(canonical(card)==canonical(read(HERE/'summary.json')), 'summary changed')
    print(text_card(card))
    print(digest(card))
