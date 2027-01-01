"""Offline paired regrade of fifteen independently replayed temporal action controls."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run470 as run
from run470 import b, digest, need, source, read, canonical

SEAL = '679bb5317cbd5c834816342d776400c508af56819d59e435e3a70fe360d0521c'
RUNNER = '3f9d25229291d80fc84849684672298592cecddb60c40a0a2d4903c7068b909d'
MODES = b.channel.MODES
TIMES = ('target_grasp','other_grasp','first_hold')
FLAGS = (*TIMES,'nominal20','strict','tolerant')


def event(value, field):
    if field in TIMES:
        return int(value[field] is not None)
    need(type(value[field]) is bool, 'expected a binary event')
    return int(value[field])


def tally(rows):
    summary, effects = {}, {}
    for mode in MODES:
        total = {k:sum(event(x[mode], k) for x in rows) for k in FLAGS}
        if mode!='native':
            total['unchanged_physics'] = sum(x[mode]['identical'] for x in rows)
            total['unchanged_signals'] = sum(x[mode]['first_signal_tick'] is None for x in rows)
        summary[mode] = total
    for field in FLAGS:
        # Order: native, only skill, only direct, both. No independence assumption.
        patterns = Counter(''.join(str(event(row[m],field)) for m in MODES) for row in rows)
        pairs = {}
        for i, mode in enumerate(MODES[1:],1):
            gained = sum(v for k,v in patterns.items() if k[0]=='0' and k[i]=='1')
            lost = sum(v for k,v in patterns.items() if k[0]=='1' and k[i]=='0')
            need(gained-lost==summary[mode][field]-summary['native'][field], 'pairing drift')
            pairs[mode] = dict(gained=gained,lost=lost)
        effects[field] = dict(patterns=dict(patterns), change_from_native=pairs,
                              combined_only=dict(gained=patterns['0001'],lost=patterns['1110']))
    return summary, effects


def compare(plan, data):
    need(digest(plan)==run.PLAN and source(HERE/'run470.py')==RUNNER and
         set(data)=={'plan','units'} and data['plan']==run.PLAN and len(data['units'])==15, 'partial inputs')
    _, panel = b.verify(plan)
    rows = [dict(model=m, role=j['role'], width=h, native=b.prior.detail(u['motion']['signals'], j['role']))
            for m,j,h,u in panel]
    for entry, unit in zip(plan['entries'], data['units'], strict=True):
        i = entry['index']
        row = panel[i]
        b.check_unit(entry,row,unit)
        mode = entry['change']['mode']
        diff = b.prior.difference(unit, row[3], entry['role'])
        # A direct-only intervention has an exact first skill block. The state and
        # raw-contact commitments cover ten-tick intervals, not single ticks.
        first = entry['change']['bytes_changed']['first']
        need(first is not None and all(x is None or x>=first for x in (
             diff['first_signal_tick'], *[diff[k][1] if diff[k] else None for k in
             ('first_state_window','first_pose_contact_window')])), 'physics changed before commands')
        rows[i][mode] = diff
    summary, effects = tally(rows)
    return dict(panel='block-time', plan=run.PLAN, seal=digest(data), starts=1, native_sources=len(panel),
                additional_policy_calls=0, physical_interventions=len(data['units']),
                ticks_per_intervention=280, assigned_writers=True, participant_score=None,
                pattern_order=list(MODES), summary=summary, effects=effects, rows=rows)


def example():
    raw = gzip.decompress((HERE/'treatments.json.gz').read_bytes())
    doc = json.loads(raw)
    need((canonical(doc)+'\n').encode('ascii')==raw and digest(doc)==SEAL, 'changed treatment file')
    return compare(read(HERE/'plan.json'),doc)


def text_card(out):
    need(out['panel']=='block-time','wrong panel')
    lines = ['Fixed native tapes | one start, five sources, 15 distinct interventions + independent replays',
             'Writer schedule fixed. No new inference, policy ranking or autonomous handover.',
             'Mean held on | target grasp | other grasp | held at height | nominal20 | strict | tolerant']
    for name in MODES:
        lines.append(f'{name:12} | '+' | '.join(f"{out['summary'][name][k]}/5" for k in FLAGS))
    lines.append('Matched event patterns (native, skill, direct, both):')
    for field in FLAGS:
        lines.append(field+': '+json.dumps(out['effects'][field]['patterns'], sort_keys=True))
    for mode in MODES[1:]:
        gains = [x[mode] for x in out['rows'] if not x['native']['nominal20'] and x[mode]['nominal20']]
        no_grasp = sum(x['target_grasp'] is None for x in gains)
        lines.append(f'{mode}: newly passing nominal20: {len(gains)}; of these, no target grasp: {no_grasp}')
    return '\n'.join(lines)


if __name__=='__main__':
    result = example()
    need(canonical(result)==canonical(read(HERE/'summary.json')), 'summary drift')
    print(text_card(result))
    print(digest(result))
