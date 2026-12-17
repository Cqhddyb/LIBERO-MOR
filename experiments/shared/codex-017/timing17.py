"""Exploratory comparison of matched evaluation clocks. No simulation required."""
import argparse
import json
from score_natural17 import HERE, records, save
import score16 as prev

CLOCKS = ('original', 'physical280', 'autonomous235', 'entry20', 'entry60', 'entry100')


def window(goal, contact, t):
    assert 10 <= t <= len(goal) == len(contact)
    inside = all(goal[t-10:t])
    touched = set(contact[t-10:t])
    strict = inside and touched == {'0'}
    relaxed = inside and touched <= {'0','2'}
    return dict(inside=int(inside), strict=int(strict), relaxed=int(relaxed), relaxed_only=int(relaxed and not strict))


def endpoints(mode, entries):
    if mode == 'original':
        return 280,235
    if mode == 'physical280':
        return 280,170
    if mode == 'autonomous235':
        return 235,235
    assert mode in CLOCKS and mode.startswith('entry')
    if None in entries:
        return 'neither_entered' if entries == (None,None) else ('no_natural_entry' if entries[0] is None else 'no_handoff_entry')
    delta = int(mode[5:])
    times = tuple(x+delta for x in entries)
    if times[0]>280 or times[1]>235:
        return 'short_followup'
    return times


def matched(stage):
    def key(r):
        return (f"{r['model']}-{r['task']}-{r['init']}", r['cell'])
    starts = {key(r):r for r in records(stage) if r['model'] in prev.MODELS and r['init']<=2}
    ends = {key(g['A']):g['A'] for g in prev.records(stage)}
    assert starts.keys() == ends.keys()
    def load(path):
        return [json.loads(x) for x in path.read_bytes().splitlines()]
    names = {(g['stem'],r['cell']):r for g in load(HERE/stage/'natural.jsonl') for r in g['rows']}
    physical = {(g['stem'],g['cell']):g['audit']['A'] for g in load(prev.HERE/stage/'audit.jsonl')}
    for k in sorted(starts):
        stem, cell = k
        def item(folder):
            doc = json.loads((folder/stage/(stem+'.json')).read_bytes())
            row, = [r for r in doc['rows'] if r['cell']==cell]
            return row
        before, after = item(HERE.parent/'codex-007'), item(prev.PREV)
        assert before['target'] == after['target'] and before['seed'] == after['seed']
        shift = 7*names[k]['names'].index(before['target'])
        goals = [bool(bits & (32<<shift)) for count,bits in before['runs'] for _ in range(count)]
        def encode(frame):
            return '0' if not frame else '2' if set(frame) == {'basket_1'} else '1'
        codes = ''.join(encode(names[k]['masks'].get(str(i),{})) for i in range(1,281))
        lifted = [bool(bits&8) for bits in bytes.fromhex(after['paths']['A']['events'])]
        pair = [(goals,codes),(lifted,physical[k]['contacts'])]
        entries = tuple(next((t for t,ok in enumerate(goal,1) if ok), None) for goal,_ in pair)
        for mode in CLOCKS:
            times = endpoints(mode,entries)
            result = dict(model=starts[k]['model'],task=starts[k]['task'],init=starts[k]['init'],cell=cell,
                          clock=mode,status=times if isinstance(times,str) else 'included')
            for i,(label,source) in enumerate([('natural', starts[k]),('handoff', ends[k])]):
                keep = result['status']=='included'
                result[label+'_entry'] = entries[i] or ''
                result[label+'_end'] = times[i] if keep else ''
                if keep:
                    scores = window(*pair[i],times[i])
                    if mode == 'original':
                        assert all(source[name]==value for name,value in scores.items())
                for name in ('inside','strict','relaxed','relaxed_only'):
                    result[label+'_'+name] = scores[name] if keep else ''
            yield result


def summarize(data):
    for model in prev.MODELS:
        for mode in CLOCKS:
            all_rows = [r for r in data if r['model']==model and r['clock']==mode]
            part = [r for r in all_rows if r['status']=='included']
            counts = {k:sum(r['status']==k for r in all_rows) for k in ('no_natural_entry','no_handoff_entry','neither_entered','short_followup')}
            assert len(part)+sum(counts.values()) == len(all_rows)
            for arm in ('natural','handoff'):
                scores = {k:sum(r[arm+'_'+k] for r in part) for k in ('inside','strict','relaxed','relaxed_only')}
                yield dict(model=model,clock=mode,arm=arm,n=len(part),**scores,**counts)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('stage',choices=['dev','diagnostic'])
    p.add_argument('--write',action='store_true')
    args = p.parse_args()
    assert __debug__
    data = list(matched(args.stage))
    save(args.stage,'timing_conditions',data,args.write)
    save(args.stage,'timing_summary',summarize(data),args.write)
    print(args.stage,len(data)//len(CLOCKS),'matched pairs verified')
