"""A score for the system is not a score for the late answer. Regrade the fixed 473 comparisons."""
from collections import Counter
from pathlib import Path
import gzip
import json
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import schedule473 as b
from schedule473 import HERE, need, canonical, digest, source, read, prev, slot

PLAN = '82bf51cd34e55f58d2d83039b12ae3c061775ea583c5a8b65aea42d72e12520d'
RUNNER = 'f347c54ead8763e5daa343ac85a56d1da406476e313e0dcfe71def864cee9214'
SEAL = '2cac06f95cc2d12c34b02dbe2997cd989d6c2148010a72899a16bffc805dbb48'


def effect(base, test, start, stop, changes):
    """One comparison, including the opportunity to keep the same command as the local controller."""
    a,z = base['blocks'],test['blocks']
    need(len(a)==len(z)==28 and 0<=start<=stop<=280 and len(test['signals'])==len(base['signals'])==280,
         'bad comparison')
    need(a[:start//10]==z[:start//10] and base['signals'][:start]==test['signals'][:start],
         'physical divergence before eligibility')
    need(all(x['axes']==y['axes'] and (10*k<stop or x['applied']==y['applied'])
             for k,(x,y) in enumerate(zip(a,z,strict=True))), 'motor axes or later command changed')
    command = base['commands']!=test['commands']
    need(command==(changes>0)==any(x['applied']!=y['applied'] for x,y in zip(a,z,strict=True)) and
         0<=changes<=stop-start, 'command difference mismatch')
    for total,field in [('raw','contacts'),('states','state')]:
        need((base[total]!=test[total])==any(x[field]!=y[field] for x,y in zip(a,z,strict=True)),
             'inconsistent physics seals')
    physics = any(base[k]!=test[k] for k in ('states','raw','signals'))
    need(command or not physics,'inconsistent reuse')
    return dict(different_commands=command,changed_ticks=changes,different_physics=physics,
                different_signals=base['signals']!=test['signals'])


def paired(row, receipts, s, grade=prev.grade):
    left = s['authority_ticks_left']
    stop = row['end']+s['window']
    start = stop-left
    grades = {arm:grade(trace,row['role']) for arm,trace in zip(slot.ARMS,receipts,strict=True)}
    base,x,y = receipts
    answers = {}
    for arm,t,count in zip(slot.ARMS[1:],(x,y),s['changed_vs_no_reply'],strict=True):
        result = effect(base,t,start,stop,count)
        a,b_ = grades['no_reply']['strict'],grades[arm]['strict']
        label = {(False,False):'neither',(False,True):'rescue',(True,False):'harm',(True,True):'both'}[a,b_]
        need(a==b_ or result['different_signals'], 'unexplained score change')
        answers[arm] = dict(**result,strict_vs_no_reply=label)
    split = grades['selected']['strict']!=grades['opposite']['strict']
    branches = effect(x,y,start,stop,left)
    need(not split or branches['different_signals'], 'unexplained split')
    return dict(start=row['start'],role=row['role'],**{k:s[k] for k in
        ('handoff','policy','mode','status','task_ticks_left','authority_ticks_left','first_authorized_tick')},
        outcomes=grades,vs_no_reply=answers,pair=branches,strict_split=split,
        strict_success_without_authority=not left and grades['selected']['strict'])


def summarize(rows):
    need(len(rows)==len({(x['start'],x['role']) for x in rows})==16 and
         len({(x['policy'],x['mode'],x['handoff']) for x in rows})==1,'incomplete stratum')
    counts = dict(Counter(r['status'] for r in rows))
    used = counts.get('active',0)
    split = sum(r['strict_split'] for r in rows)
    outcomes,comparisons = {},{}
    for arm in slot.ARMS:
        outcomes[arm] = {k:sum(r['outcomes'][arm][k] for r in rows) for k in
                         ('strict','tolerant','nominal20','lowered','high_loss','final_window')}
        if arm=='no_reply':
            continue
        series = [r['vs_no_reply'][arm] for r in rows]
        comp = {k:sum(t[k] for t in series) for k in ('different_commands','different_physics','different_signals')}
        hist = Counter(t['strict_vs_no_reply'] for t in series)
        need(sum(hist.values())==16 and hist['rescue']-hist['harm']==outcomes[arm]['strict']-outcomes['no_reply']['strict']
             and hist['rescue']+hist['harm']<=comp['different_signals']<=comp['different_physics']<=comp['different_commands']<=used,
             'inconsistent paired outcomes')
        comparisons[arm] = dict(**comp,**{k:hist[k] for k in ('rescue','harm','neither','both')})
    wins = sum(r['strict_split'] and r['outcomes']['selected']['strict'] for r in rows)
    phys = sum(r['pair']['different_physics'] for r in rows)
    need(wins<=split<=phys<=used==sum(x['pair']['different_commands'] for x in rows), 'not nested')
    return dict(total=len(rows),status=counts,active=used,outcomes=outcomes,vs_no_reply=comparisons,
                pair_physics=phys,pair_strict_split=split,selected_on_splits=prev.progress.ratio(wins,split),
                strict_success_without_authority=sum(r['strict_success_without_authority'] for r in rows))


def compare(plan,data):
    need(digest(plan)==PLAN and data['plan']==PLAN and set(data)=={'units','plan'} and
         len(data['units'])==64 and source(HERE/'run473.py')==RUNNER, 'unknown release')
    prior = prev.example()
    need(digest(prior)==b.REFERENCE, 'changed blocking condition')
    cells = b.d.originals()
    b.verify(plan,cells)
    seen = {k:prev.baseline(cells[n][3][arm]) for k,(n,arm) in b.existing(cells).items()}
    for entry,unit in zip(plan['entries'],data['units'],strict=True):
        key = entry['key']
        need(key not in seen, 'reuse must not be a new execution')
        seen[key] = prev.witness(entry,unit,cells[entry['cell']])
    # Only after every physical commitment is checked: grade each exact trace/role once.
    # All aliases still undergo their own clock, scope and effect checks.
    cache = {}
    def grade(trace, role):
        key = (digest(trace['signals']),role)
        if key not in cache:
            cache[key] = prev.grade(trace,role)
        return cache[key]
    rows = [paired(cells[r['cell']][0],[seen[k] for k in r['keys']],r['schedule'],grade) for r in plan['records']]
    summary = {str(h):{policy:{mode:summarize([r for r in rows if
        (r['handoff'],r['policy'],r['mode'])==(h,policy,mode)]) for mode in b.d.MODES}
        for policy in slot.POLICIES} for h in (150,210)}
    return dict(panel='expiring-authority',plan=PLAN,seal=digest(data),reference=b.REFERENCE,starts=4,
                instructions_per_start=4,decisions=32,logical_rows=len(rows),archived_distinct=32,
                new_executions=64,independent_replays=64,new_model_requests=0,online_pace=None,
                participant_score=None,summary=summary,rows=rows)


def example():
    raw = gzip.decompress((HERE/'treatments.json.gz').read_bytes())
    data = json.loads(raw)
    need(digest(data)==SEAL and raw==(canonical(data)+'\n').encode('ascii'), 'unknown evidence')
    return compare(read(HERE/'plan.json'),data)


def text_card(report):
    need(report['panel']=='expiring-authority','wrong example')
    lines = ['40-tick gripper authority | fixed 280-tick motor timeline | 4 starts x 4 instructions per row',
             'One archived visual choice per handoff. Quarter time is hypothetical. Not a new model score.',
             'Handoff | Local rule | Wait | Active | Strict: silent / chosen / opposite | Chosen rescues / harms vs silent | Strict successes without authority']
    for end,block in report['summary'].items():
        for policy in slot.POLICIES:
            for mode in b.d.MODES:
                g = block[policy][mode]
                scores = ' / '.join(str(g['outcomes'][arm]['strict']) for arm in slot.ARMS)
                x = g['vs_no_reply']['selected']
                lines.append(f"{end} | {policy:5} | {mode:7} | {g['active']}/16 | {scores} | "
                             f"{x['rescue']} / {x['harm']} | {g['strict_success_without_authority']}")
    lines.append('Silent = same local controller without any answer. Expired success is not evidence of reasoning.')
    return '\n'.join(lines)


if __name__=='__main__':
    report = example()
    need(canonical(report)==canonical(read(HERE/'summary.json')), 'summary changed')
    print(text_card(report))
    print(digest(report))
