"""Rebuild the native evidence snapshot from upstream ledgers, without joining to 231."""
import argparse
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'codex-222-atlas-pack-policies'))
import card222 as pack
from card222 import p, encode, need, read, sha
import card182 as original
from card182 import components
import plan172
import plan177

# 222 remains open. Its data here are a committed subset, not a query for the latest shard.
SHARDS = {'molmo': {-1: pack.PILOTS['molmo']}, 'tbd': {-1: pack.PILOTS['tbd'],
          0:'e1259847ec20be3762c3f4023ae636f9d6cfe53d270d82d46fbe498ca6b30b89'}}
MODELS = ('tbd','molmo')


def digest(doc):
    return sha(encode(doc))


def observation(proof):
    end = proof['handover'] if 'handover' in proof else proof['end']
    return dict(trace=proof['trace'], end=end, rgb=proof['rgb'])


def binding(meta, proof):
    return dict(request=meta['request_id'], bddl=meta['bddl_sha256'], start=meta['start_id'],
                seed=meta['seed'], semantic=meta['semantic_id'], **observation(proof))


def closed(meta, proof, result, flags, profile):
    need(p.key(meta, profile['identity']) == result['key'] and result['condition'] == 'clean'
         and digest(result['physical']) == result['replay'], 'identity drift or unmatched replay')
    terms = result['physical']['process']['terminal']
    atoms = result['physical']['dual']['atoms']
    wanted = [atoms[k] for k in meta['goal'].split('-')]
    need(len(wanted) == 2 and all(len(v) == 560 for v in wanted), 'not a full dual trace')
    first = [v.find('3'*10) + 10 if '3'*10 in v else None for v in wanted]
    last = [v.endswith('3'*10) for v in wanted]
    progress = flags['progress']
    need(progress['any_local'] is any(first) and progress['final_local'] == sum(last)
         and [progress['first'][g] for g in meta['goal'].split('-')] == first and
         [progress['terminal'][g] for g in meta['goal'].split('-')] == last, 'local event mismatch')
    goal = all(all(int(c) & 1 for c in v[-10:]) for v in wanted)
    need(flags['strict'] is (goal and not terms['terminal_contact_steps']) and
         flags['tolerant'] is (goal and all(all(not (int(c)&4) for c in v[-10:]) for v in wanted)
                               and flags['minimal_collateral']), 'endpoint mismatch')
    return dict(**binding(meta, proof), key=result['key'], replay=result['replay'], raw=digest(result),
                profile=proof['profile'], strict=flags['strict'], tolerant=flags['tolerant'],
                first_pass=flags['first_pass'], first=first, last=last)


def high_panel(triple, profile, count):
    plan, pin, data = triple
    need(plan['identity'] == profile['identity'] and plan['horizon'] == profile['horizon'] and
         components.score(plan,pin,data)['complete'], 'wrong native profile or incomplete roster')
    tasks = components.index(plan, pin)
    by_key = {row['result']['key']:row for row in data['rows']}
    need(len(by_key) == len(data['rows']) and by_key.keys() == tasks.keys(), 'not a one-to-one ledger')
    rows = []
    for key, (t,budget,proof) in tasks.items():
        if budget != 560:
            continue
        row = by_key[key]
        need(proof == row['proof'] and t.goal in components.GOALS, 'different starting evidence')
        flags = components.validate(t, budget, proof, row['result'], plan)
        meta = t.scene.compile(t.init,t.goal)[0]
        rows.append(closed(meta,proof,row['result'],flags,profile))
    need(len(rows) == count, 'missing dual results')
    return dict(plan=pin, rows=rows)


def low_panel(module, roster, profile):
    spec,pin = module.locked()
    card, items = roster
    need(not card['missing'] and card['plan'] == pin and len(items) == 240 and
         all(spec[k] == profile[k] for k in ('profile','identity','horizon')), 'low panel drift')
    rows = []
    for i in range(len(spec['keys'])):
        t, proof, ticket = p.first.branch((spec,pin),i)
        if t.budget != 560:
            continue
        flags, result = items[t]
        need(result['key'] == ticket['key'], 'different low ticket')
        meta = t.scene.compile(t.init,t.goal)[0]
        rows.append(closed(meta,dict(proof,profile=spec['profile']),result,flags,profile))
    need(len(rows) == 80, 'wrong low roster')
    return dict(plan=pin, rows=rows)


def screened_out():
    initial, proof = plan172.reference()
    complement = plan177.gate.locked()[0]
    groups = [(initial['jobs'][::2], proof['rejected']), (complement['jobs'],plan177.locked()[0]['rejected'])]
    out = []
    for jobs, reasons in groups:
        for j in jobs:
            if j['scene'] in reasons:
                need(reasons[j['scene']] == ['pixels'], 'not a pure camera exclusion')
                out.append(p.bank.SCENES[j['scene']].start(j['init'])['start_id'])
    need(len(set(out)) == len(out) == 3, 'unmatched rejection')
    return out


def shared(roster, name):
    spec, pin = roster
    receipts = {}
    for shard, expected in SHARDS[name].items():
        raw = ((pack.HERE / f'{name}-pilot.json').read_bytes().replace(b'\r\n',b'\n') if shard == -1 else
               gzip.decompress((pack.HERE / f'{name}-shard{shard}.json.gz').read_bytes()))
        docs = json.loads(raw)
        need(encode(docs)+b'\n' == raw and digest(docs) == expected, 'different 222 source')
        for i, doc in zip(p.ids(spec,shard), docs, strict=True):
            pack.r.check(roster,name,i,doc)
            need(i not in receipts, 'overlap with pilot')
            receipts[i] = dict(replay=doc['replay'],raw=digest(doc))
    rows = []
    for job in spec['jobs']:
        i = job['index']
        s, _, ticket = p.branch(roster,name,i)
        meta = s.compile()[0]
        rows.append(dict(**binding(meta,job['proof']), key=ticket['key'], index=i,
                         profile=ticket['profile'], receipt=receipts.get(i)))
    return dict(plan=pin, rows=rows)


def build():
    roster = p.locked()
    profiles = roster[0]['profiles']
    need(roster[1] == pack.r.PLAN and tuple(roster[0]['pilot']) == (0,17), 'changed open roster')
    left, first_molmo, _ = original.sources()
    report, _, next_molmo, _ = original.collect(original.first.load(original.HERE))
    expected = read(original.HERE / 'card.json')
    need(report['complete'] and report['bindings'] == expected['bindings'] and
         report['plan'] == expected['plan'], 'changed Molmo evidence')
    low = pack.previous
    panels = {}
    for name, high, module, results in [('tbd',left,p.second,low.original.recount(low.p,low.PLAN,low.PILOT)),
                                       ('molmo',(first_molmo,next_molmo),p.first,low.original.recount())]:
        profile = profiles[name]
        panels[name] = dict(first=high_panel(high[0],profile,178), next=high_panel(high[1],profile,152),
                            low=low_panel(module,results,profile), shared=shared(roster,name))
    return dict(schema='joint-native-sources-v1', snapshot='f844d46', profiles=profiles,
                camera_excluded=screened_out(), panels=panels)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--freeze',action='store_true')
    args = ap.parse_args()
    raw = encode(build()) + b'\n'
    path = HERE/'native.json.gz'
    if args.freeze:
        with path.open('xb') as stream:
            stream.write(gzip.compress(raw,mtime=0))
    need(gzip.decompress(path.read_bytes()) == raw, 'source projection drift')
    print(sha(raw))
