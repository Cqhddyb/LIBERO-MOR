"""Did the system complete the requested slide, its reverse, or neither?

This post-hoc reader has no scoring bypass: it consumes complete authority
triads through their original gate. Rejudging is not a second execution.
"""
import argparse
import csv
import io
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vla_diag_rua_triad_card as card
import vla_diag_rua_triad_report as reports
from vla_diag_rua_triad_card import COMPARISONS, MODES, encode, need, pair_name, pin

ROOT = card.SHARED/'codex-375-rua-visual-triad-card'
EVENTS = ('requested','reverse','aligned_only','unaligned')
CODES = tuple(a+b for a,b in product('AB-',repeat=2))


def classify(role, outcome):
    own, reverse, aligned = (outcome[k] for k in ('strict','swapped','relation'))
    need(type(role) is int and role in (0,1) and all(type(v) is bool for v in (own, reverse, aligned)),
         'unknown verdict')
    need(own+reverse <= int(aligned), 'strict requires unique slider and final alignment')
    if own:
        return 'requested', 'AB'[role]
    if reverse:
        return 'reverse', 'BA'[role]
    return ('aligned_only' if aligned else 'unaligned'), '-'


def same_actions(a, b):
    need(a['front'] == b['front'] and a['motion']['start'] == b['motion']['start'] and
         a['x'] == b['x'] and a['z'][0] == b['z'][0] and a['request'] != b['request'], 'unmatched roles')
    if a['motion']['commands'] != b['motion']['commands']:
        return False
    need(encode(dict(a['motion'],key='')) == encode(dict(b['motion'],key='')) and
         a['z'] == b['z'] and a['chain'] == b['chain'], 'same commands, different physical evidence')
    return True


def reset(pair, material):
    left, right = pair
    i = left['index']
    need(right['index'] == i and (left['role'],right['role']) == (0,1) and
         left['target'] != right['target'] and left['graph'] == right['graph'], 'missing role reversal')
    item = dict(index=i, surface=left['surface'], graph=left['graph'], A=left['target'], B=right['target'])
    for mode in MODES:
        copies = [material[r['request'],mode] for r in pair]
        same = same_actions(*copies)
        decisions = [classify(r['role'],r['modes'][mode]) for r in pair]
        code = ''.join(obj for _,obj in decisions)
        need(not same or code[0] == code[1], 'a role-blind action cannot strictly solve both instructions')
        item[mode] = dict(events=[name for name,_ in decisions], code=code, same_actions=same)
    for a,b in COMPARISONS:
        changed = []
        for j, r in enumerate(pair):
            c = r['pairs'][pair_name(a,b)]['changed_ticks'] > 0
            need(c or item[a]['events'][j] == item[b]['events'][j], 'unearned role change')
            changed.append(c)
        item[pair_name(a,b)] = changed
    return item


def tally(block, mode):
    rows = [s[mode] for s in block]
    codes = {k:sum(v['code'] == k for v in rows) for k in CODES}
    counts = {k:sum(v['events'].count(k) for v in rows) for k in EVENTS}
    need(sum(codes.values()) == len(rows) and sum(counts.values()) == 2*len(rows), 'incomplete partition')
    one = codes['AA']+codes['BB']+codes['A-']+codes['-B']
    need(counts['requested'] == 2*codes['AB']+one, 'strict margins disagree')
    return dict(events=counts, codes=codes, relation=2*len(rows)-counts['unaligned'],
                geometric_excess=counts['reverse']+counts['aligned_only'],
                both_aligned=sum('unaligned' not in r['events'] for r in rows),
                both_with_role=sum('-' not in r['code'] for r in rows),
                any_requested=codes['AB']+one, one_requested=one,
                both_requested=codes['AB'], both_reversed=codes['BA'],
                same_object=codes['AA']+codes['BB'], same_object_different_actions=sum(
                    r['code'] in ('AA','BB') and not r['same_actions'] for r in rows),
                same_actions=sum(v['same_actions'] for v in rows))


def transition(block, a, b):
    event = {x:{y:0 for y in EVENTS} for x in EVENTS}
    code = {x:{y:0 for y in CODES} for x in CODES}
    gained, lost = [], []
    for row in block:
        left, right = row[a],row[b]
        for x,y in zip(left['events'],right['events'],strict=True):
            event[x][y] += 1
        before, after = left['code'], right['code']
        code[before][after] += 1
        if before != 'AB' and after == 'AB':
            gained.append(row['index'])
        if before == 'AB' and after != 'AB':
            lost.append(row['index'])
    return dict(events=event, codes=code, gained_both=gained, lost_both=lost,
                changed_requests=sum(sum(r[pair_name(a,b)]) for r in block))


def summarize(block):
    return dict(resets=len(block), requests=2*len(block), modes={m:tally(block,m) for m in MODES},
                pairs={pair_name(a,b):transition(block,a,b) for a,b in COMPARISONS})


def analyze(doc, plan_pin, seal, *, example=False):
    if example:
        # The native reader checks original keys, development receipts, every
        # candidate splice, timing, scores and the three independent phase pins.
        sys.path.insert(0,str(ROOT))
        import example375
        doc, origins, native = example375.project()
        plan_pin, seal = pin(doc['plan']), pin(doc)
    else:
        origins = native = None
    rows = card.recount(doc, plan_pin, seal, original=native)
    base = reports.report(rows,plan_pin,seal,doc['plan']['policy'],origins)
    if example:
        example375.compare(rows)
        for name, value in reports.products(rows,base).items():
            need((ROOT/'triad'/name).read_bytes().replace(b'\r\n',b'\n') == value, 'different original '+name)
    material = {(r['request'],r['mode']):r for r in doc['trials']}
    need(len(material) == 96, 'duplicate authority receipt')
    starts = [reset(pair,material) for pair in reports.group(rows,'index').values()]
    result = dict(schema='reciprocal-slider-v1', plan=plan_pin, projection=seal, authority_card=pin(base),
                  **summarize(starts), by_surface={g:summarize(block) for g,block in reports.group(starts,'surface').items()})
    for m in MODES:
        old, new = base['modes'][m], result['modes'][m]
        need((old['strict'],old['swapped'],old['relation'],old['two_roles']) ==
             (new['events']['requested'],new['events']['reverse'],new['relation'],new['both_requested']),
             'role recount changed the original score')
    for key, v in result['pairs'].items():
        need(v['changed_requests'] == base['pairs'][key]['changed_ticks_positive'], 'command count mismatch')
    return result, starts


def table(starts):
    buf = io.StringIO(newline='')
    for i, r in enumerate(starts):
        line = {k:r[k] for k in ('index','surface','graph','A','B')}
        for m in MODES:
            v = r[m]
            line[m+'_A'], line[m+'_B'] = v['events']
            line[m+'_code'] = v['code']
            line[m+'_same_actions'] = v['same_actions']
        for a,b in COMPARISONS:
            key = pair_name(a,b)
            line[key+'_changed_A'], line[key+'_changed_B'] = r[key]
        if i == 0:
            writer = csv.DictWriter(buf,fieldnames=list(line),lineterminator='\n')
            writer.writeheader()
        writer.writerow(line)
    return buf.getvalue().encode('ascii')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--example', action='store_true')
    source.add_argument('--ledger', type=Path)
    parser.add_argument('--plan')
    parser.add_argument('--seal')
    destination = parser.add_mutually_exclusive_group()
    destination.add_argument('--out',type=Path)
    destination.add_argument('--verify',type=Path)
    o = parser.parse_args()
    if o.example:
        need(o.plan is None and o.seal is None, 'do not mix external pins and native keys')
        result, starts = analyze(None,None,None,example=True)
    else:
        need(card.valid(o.plan) and card.valid(o.seal), 'missing independent pins')
        result, starts = analyze(card.load_projection(o.ledger),o.plan,o.seal)
    files = {'roles.json':encode(result)+b'\n','resets.csv':table(starts)}
    if o.out:
        o.out.mkdir(exist_ok=False)
        for name, data in files.items():
            with (o.out/name).open('xb') as f:
                f.write(data)
    elif o.verify:
        need({p.name for p in o.verify.iterdir()} == set(files), 'unexpected files')
        for name, data in files.items():
            path = o.verify/name
            need(not path.is_symlink() and path.read_bytes().replace(b'\r\n',b'\n') == data, 'changed '+name)
    else:
        print(json.dumps(result,indent=2,sort_keys=True))
        return
    print('authority', result['authority_card'], 'roles', pin(result))
    for m, v in result['modes'].items():
        print(m,v['events'],v['codes'])


if __name__ == '__main__':
    main()
