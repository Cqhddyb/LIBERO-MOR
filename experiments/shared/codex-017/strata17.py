"""Exploratory reviewer follow-up. The original denominators remain in camera_summary."""
import argparse
import csv
import json
from score_natural17 import HERE, records as natural, save, first_run
from score_camera17 import ARMS, records, prev


def lines(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def hold(goal, contact, first):
    assert len(goal) == len(contact)
    assert first_run([g and v=='0' for g,v in zip(goal,contact,strict=True)]) == first
    follow = bool(first and first+20<=len(goal))
    active = follow and all(goal[first:first+20])
    touched = set(contact[first:first+20]) if follow else set()
    return dict(ever=int(bool(first)),followed=int(follow),inside=int(active),
                strict20=int(active and touched=={'0'}),relaxed20=int(active and touched<={'0','2'}))


def retention(stage):
    initial = {(f"{r['model']}-{r['task']}-{r['init']}",r['cell']):r for r in natural(stage)}
    items = []
    for group in lines(HERE/stage/'natural.jsonl'):
        stem = group['stem']
        old = json.loads((HERE.parent/'codex-007'/stage/(stem+'.json')).read_bytes())
        for r,p in zip(old['rows'],group['rows'],strict=True):
            start = initial.pop((stem,r['cell']))
            offset = 7*p['names'].index(r['target'])
            goal = [bool(code & (32<<offset)) for n,code in r['runs'] for _ in range(n)]
            contact = ['0']*280
            for t,frame in p['masks'].items():
                contact[int(t)-1] = '2' if set(frame)=={'basket_1'} else '1'
            items.append(dict(model=start['model'],mode='natural',**hold(goal,contact,start['strict_first'])))
    assert not initial
    refs = {(f"{r['model']}-{r['task']}-{r['init']}",r['cell']):r for g in prev.records(stage) for r in [g['A']]}
    for p in lines(prev.HERE/stage/'audit.jsonl'):
        stem,cell = p['stem'],p['cell']
        base = refs.pop((stem,cell))
        doc = json.loads((prev.PREV/stage/(stem+'.json')).read_bytes())
        r, = [r for r in doc['rows'] if r['cell']==cell]
        goal = [bool(v&8) for v in bytes.fromhex(r['paths']['A']['events'])]
        t = base['strict_first']
        items.append(dict(model=base['model'],mode='handoff',
                          **hold(goal,p['audit']['A']['contacts'],t+r['h'] if t else '')))
    assert not refs
    for model,mode in sorted({(r['model'],r['mode']) for r in items}):
        part = [r for r in items if (r['model'],r['mode'])==(model,mode)]
        counts = {k:sum(r[k] for r in part) for k in ('ever','followed','inside','strict20','relaxed20')}
        yield dict(model=model,mode=mode,n=len(part),**counts,short_followup=counts['ever']-counts['followed'])


def strata(stage):
    groups = records(stage)
    with (HERE.parent/'codex-004/physical_v1.csv').open(encoding='utf8') as f:
        slots = {(r['source_task'],int(r['init_index']),r['cell']):r['target_slot'] for r in csv.DictReader(f)}
    tasks = sorted({k[0] for k in slots})
    full = {}
    for root,arms in [(prev.HERE, 'BE'),(HERE,'FG')]:
        for g in lines(root/stage/'audit.jsonl'):
            for arm in arms:
                full[g['stem'],g['cell'],arm] = g['audit'][arm]['contacts']
    for g in groups:
        for arm,r in g.items():
            r['slot'] = slots[tasks[r['task']],r['init'],r['cell']]
            # Physical slot labels are task specific. Task 4 starts A in Slot_B.
            pair = tasks[r['task']],r['init']
            first = slots[(*pair,'original_A')]
            second = slots[(*pair,'original_B')]
            assert {first,second} == {'Slot_A','Slot_B'}
            assert first == slots[(*pair,'swapped_B')] and second == slots[(*pair,'swapped_A')]
            c = full.pop((f"{r['model']}-{r['task']}-{r['init']}",r['cell'],arm))
            flags = ''.join('1' if int(x)&4 else '0' for x in c)
            assert flags.count('1') == r['other_steps']
            r['other_total3'] = int(flags.count('1')>=3)
            r['other_run3'] = int('111' in flags)
    assert not full
    for model in prev.MODELS:
        for state in ('all','confirmed','unresolved'):
            for loc in ('both','Slot_A','Slot_B',*prev.CELLS):
                for arm in ARMS:
                    part = [r for g in groups for r in [g[arm]] if r['model']==model and
                            (state=='all' or (state=='confirmed')==bool(r['confirmed'])) and
                            loc in ('both',r['cell'],r['slot'])]
                    metrics = ('regrasp','relift','strict','relaxed','other_total3','other_run3')
                    yield dict(model=model,state=state,location=loc,arm=arm,n=len(part),
                               **{k:sum(r[k] for r in part) for k in metrics})


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('stage',choices=['dev','diagnostic'])
    p.add_argument('--write',action='store_true')
    args = p.parse_args()
    assert __debug__
    save(args.stage,'retention',retention(args.stage),args.write)
    save(args.stage,'camera_strata',strata(args.stage),args.write)
    print(args.stage,'verified follow-up and location strata')
