"""Offline, post-hoc initial grant intervention. No new perception or skill decisions."""
import argparse
import csv
import io
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent/'codex-375-rua-visual-triad-card')]
import example375 as prior
from example375 import live as a, card
from read374 import enc, need, file_sha, pin, read, save, sha, valid
import vla_diag_rua_triad_report as reports

VERSION = 'one-look-counterfactual-return-v1'
CARD = '797a78c242dba0156c98cb60fafada9390acf3cb585dfc16ada8d9ba7cfdd020'


def interval(bits):
    need(all(v is None or type(v) is bool for v in bits), 'missing or non-binary outcome')
    return [bits.count(True),len(bits)-bits.count(False)]


def bounds(trials):
    """Direct is observed. A grant, not Full Skill, is the other possible continuation."""
    need(all(type(d) is bool and (g is None or type(g) is bool) for d,g in trials), 'invalid state')
    return dict(always=interval([g for _,g in trials]), best=interval([d or g for d,g in trials]),
                gains=interval([g for d,g in trials if not d]),
                losses=interval([None if g is None else not g for d,g in trials if d]))


def roster():
    doc, origins, native = prior.project()
    plan, seal = pin(doc['plan']), pin(doc)
    rows = card.recount(doc,plan,seal,original=native)
    prior.compare(rows)
    result = reports.report(rows,plan,seal,doc['plan']['policy'],origins)
    need(pin(result) == CARD, 'wrong measured triads')
    for name, raw in reports.products(rows,result).items():
        need((prior.HERE/'triad'/name).read_bytes().replace(b'\r\n',b'\n') == raw, 'card drift')
    lookup = {(t['request'],t['mode']):t for t in doc['trials']}
    return rows, lookup


def source(row, d):
    if row['requested']:
        return 'observed'
    return 'identical' if d['offers'][0] == d['offers'][1] else 'missing'


def claim(used, candidates):
    need(len(candidates) == 33 and all(valid(v) for v in candidates) and not used.intersection(candidates),
         'already executed or duplicate splice')
    used.update(candidates)


def prepare():
    rows, lookup = roster()
    cells, states = [], []
    prior_keys = {r['motion']['key'] for r in lookup.values()}
    for i in card.RESETS:
        qualified = card.references()[i]['arms']
        prior_keys.update(t['key'] for t in qualified)
        used = {t['motion']['commands'] for t in qualified}
        for j in (0,1):
            req = a.task.generate(i,j)[0]['request']
            used.update(lookup[req,m]['motion']['commands'] for m in a.MODES)
        for j in (0,1):
            r = rows[len(cells)]
            req = r['request']
            need((i,j) == (r['index'],r['role']), 'wrong order')
            d, s, h = (lookup[req,m] for m in a.MODES)
            observed = source(r,d)
            key = back = expected = trigger = None
            if observed == 'missing':
                b = a.f.route(d['x'],a.motors()['means'])
                heads = [head for head in range(16) if a.motor_digest(b,head) in d['offers']]
                need(len(heads) == 2, 'ambiguous selection')
                u,v = sorted(heads,key=lambda q:d['offers'].index(a.motor_digest(b,q)))
                spec = a.sealed()[f'{b}:{u}:{v}']
                need(spec['delta'] == d['delta'], 'incorrect proposal divergence')
                claim(used,spec['hashes'])
                back, trigger = card.authority('hybrid',True,s['z'])
                expected = spec['hashes'][back-223]
                key = pin([VERSION,CARD,req,d['offers'],spec,back,trigger])
                need(key not in prior_keys, 'issued key')
                prior_keys.add(key)
            cells.append(dict(index=i, role=j, request=req, source=observed, key=key, back=back,
                              trigger=trigger, expected=expected, offers=d['offers']))
            states.append((r['modes']['direct']['strict'],
                           None if observed == 'missing' else r['modes']['hybrid']['strict']))
    manifest = dict(version=VERSION,card=CARD,trial_plan=prior.PRIOR,prior_bounds=bounds(states),cells=cells,
                    sources={p:file_sha(HERE/p) for p in ['run377.py','read377.py']})
    need(len(cells)==32 and len(missing(manifest))==13, 'unexpected unobserved subset')
    return manifest, rows, lookup


def missing(plan):
    return [c for c in plan['cells'] if c['source']=='missing']


def lock():
    plan, rows, lookup = prepare()
    need(enc(plan)==enc(read(HERE/'plan.json')), 'changed roster')
    return plan, rows, lookup


def permit(plan):
    return dict(plan=pin(plan), keys=[c['key'] for c in missing(plan)])


def verify_forced(cell, measured, lookup):
    need(set(measured)=={'key','x','z','owner','motion','chain','wall_ns','replay','replay_ns'} and
         cell['source']=='missing' and valid(cell['key']) and cell['key']==measured['key'], 'unexpected grant')
    i,j,req = cell['index'],cell['role'],cell['request']
    skill = lookup[req,'skill']
    z,chain,m = measured['z'],measured['chain'],measured['motion']
    cut, reason = card.authority('hybrid',True,z)
    need((cut,reason)==(cell['back'],cell['trigger']) and measured['owner']=='S'*cut+'B'*(a.N-cut),
         'handback drift')
    need(type(measured['x']) is int and measured['x']==skill['x'] and z[:cut+1]==skill['z'][:cut+1] and
         type(chain) is list and len(chain)==a.N and all(valid(h) for h in chain) and pin(chain)==m['states'] and
         chain[:cut]==skill['chain'][:cut] and m['signals'][:cut]==skill['motion']['signals'][:cut],
         'different physical prefix')
    need(m['commands']==cell['expected'] and measured['replay']==pin([measured['x'],z,m]), 'bad write or replay')
    receipt = dict(key=cell['key'],motion=m,wall_ns=measured['wall_ns'],replay_ns=measured['replay_ns'],
                   replayed=pin(m))
    verdict = a.scene.old.audit.recount_arm(receipt,cell['key'],a.initial(i,j)['start'],a.scene.ARMS[j])
    return verdict[j]['strict']


def report(plan, rows, lookup, supplements):
    need(len(supplements)==len(missing(plan)), 'partial or excess control')
    results = {}
    for c,m in zip(missing(plan),supplements,strict=True):
        results[c['request']] = verify_forced(c,m,lookup)
    output = []
    for cell,prior_row in zip(plan['cells'],rows,strict=True):
        req = cell['request']
        need(req==prior_row['request'], 'request drift')
        d,s,h = [prior_row['modes'][k] for k in card.MODES]
        old = cell['source']=='observed'
        grant = results[req] if cell['source']=='missing' else h['strict']
        need(h['strict']==(grant if old else d['strict']), 'changed original outcome')
        output.append(dict(index=cell['index'], role=cell['role'], target=prior_row['target'],
                           surface=prior_row['surface'], source=cell['source'], direct=d['strict'],
                           skill=s['strict'], hybrid=h['strict'], always=grant, best=d['strict'] or grant,
                           saved=not d['strict'] and grant, harmed=d['strict'] and not grant,
                           vs_skill=grant!=s['strict'], cut=h['writer_ticks'] if old else cell['back'],
                           reason=h['reason'] if old else cell['trigger']))
    columns = ('direct','skill','hybrid','always','best')
    pairs = reports.group(output,'index')
    need(len(pairs)==16 and all([r['role'] for r in v]==[0,1] for v in pairs.values()), 'wrong pairs')
    totals = {k:sum(r[k] for r in output) for k in columns}
    need([totals[k] for k in columns[:3]]==[11,28,19], 'original result drift')
    dual = {k:sum(all(r[k] for r in pair) for pair in pairs.values()) for k in columns}
    breakdown = {}
    for src in ('observed','identical','missing'):
        selected = [r for r in output if r['source']==src]
        breakdown[src] = dict(n=len(selected), **{k:sum(r[k] for r in selected) for k in
                              (*columns,'saved','harmed','vs_skill')})
    after = bounds([(r['direct'],r['always']) for r in output])
    need(all(low<=after[k][0]==after[k][1]<=high for k,(low,high) in plan['prior_bounds'].items()),
         'post-run count outside original envelope')
    summary = dict(plan=pin(plan), records=pin(supplements), rows=pin(output), before=plan['prior_bounds'],
                   after=after, totals=totals, dual=dual, by_source=breakdown,
                   new_rise=sum(c['trigger']=='rise' for c in missing(plan)),
                   new_cap=sum(c['trigger']=='cap' for c in missing(plan)))
    buf = io.StringIO(newline='')
    writer = csv.DictWriter(buf, fieldnames=list(output[0]), lineterminator='\n')
    writer.writeheader()
    writer.writerows(output)
    return summary,buf.getvalue().encode('ascii')


def verify():
    state = lock()
    out, table = report(*state, read(HERE/'forced.json.gz'))
    need(enc(out)==enc(read(HERE/'summary.json')) and
         (HERE/'requests.csv').read_bytes().replace(b'\r\n',b'\n')==table, 'output drift')
    return out


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument('--freeze',type=Path)
    group.add_argument('--release',action='store_true')
    group.add_argument('--verify',action='store_true')
    opt = cli.parse_args()
    if opt.freeze:
        import run377 as runner
        p, rows, lookup = prepare()
        runner.originals(opt.freeze.resolve(),p,lookup)
        save(HERE/'plan.json',p)
        print('plan',pin(p),len(missing(p)),p['prior_bounds'])
    elif opt.release:
        need(not (HERE/'forced.json.gz').exists(), 'closed')
        order = permit(lock()[0])
        save(HERE/'release.json',order)
        print('release',pin(order),len(order['keys']))
    else:
        outcome = verify()
        print(pin(outcome), outcome)
