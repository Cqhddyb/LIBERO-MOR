"""Writer-neutral execution stress for a completed Atlas pairs run. No simulator needed to score."""
import argparse
from collections import Counter
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import vla_diag_pair_host as h
from vla_diag_pair_host import canonical, digest, need, pairs, read, save, sha, source, valid

VERSION = 'atlas-pairs-xyz-half-ticks-121-160-v1'
BEGIN, END = 120, 160   # zero-based, half-open
STRIDE = 28             # seven little-endian float32 commands per tick


def sources():
    return dict(host=h.host_pin(), gain=source(Path(__file__)), runtime=source(HERE/'vla_diag_rua_gain_runtime.py'))


def freeze(cat, base):
    plan, pin, evidence, seal = base
    h.verify(cat, plan, pin, evidence, seal)
    # Changing subset, evidence timing or the host must not mint replacement action keys.
    actor = dict(plan['actor'], protocol=VERSION)
    reg = pairs.registration(cat, digest(actor), plan['ids'])
    return dict(protocol=VERSION, sources=sources(), actor=actor, ids=plan['ids'],
                clean=dict(pin=pin, seal=seal), registration=reg, commitment=digest(reg))


def check(cat, base, plan, pin):
    need(pin == digest(plan) and canonical(plan) == canonical(freeze(cat, base)), 'wrong clean run or gain plan')


def reference(raw, at):
    """Independent scalar oracle on the organizer side; preserves signed zero and non-XYZ bits."""
    need(type(at) is int and at >= 0 and raw and len(raw) % STRIDE == 0, 'malformed proposal')
    out = bytearray(raw)
    changed = 0
    for k, row in enumerate(struct.iter_unpack('<7f', raw)):
        need(all(-1 <= f <= 1 for f in row), 'invalid pre-filter value')
        if BEGIN <= at + k < END:
            xyz = struct.pack('<3f', *(f/2 for f in row[:3]))
            i = k*STRIDE
            changed += xyz != raw[i:i+12]
            out[i:i+12] = xyz
    return bytes(out), changed


def proof(key, proposals, delivered, blocks, chunk):
    """Compare BOTH private tapes to the native window, not just aggregate distances."""
    size = chunk*STRIDE
    need(len(proposals) == len(delivered) == size*len(blocks), 'incomplete command tapes')
    parts = []
    for k, b in enumerate(blocks):
        raw = proposals[k*size:(k+1)*size]
        expected, n = reference(raw, k*chunk)
        need(delivered[k*size:(k+1)*size] == expected and b['selected'] == b['applied'] == sha(expected),
             'wrong time, axes, gain or actual delivery')
        parts.append(dict(proposed=sha(raw), changed=n))
    return dict(key=key, original=sha(proposals), blocks=parts)


def audit_filter(job, trace, witness, chunk):
    need(set(witness) == {'key','original','blocks'} and witness['key'] == job['key'] and
         valid(witness['original']) and type(witness['blocks']) is list, 'wrong proposal receipt')
    counts = Counter(direct=0, skill=0)
    for b, w in zip(trace['blocks'], witness['blocks'], strict=True):
        t = b['at']
        limit = max(0, min(t+chunk, END) - max(t, BEGIN))
        need(set(w) == {'proposed','changed'} and valid(w['proposed']) and
             h.natural(w['changed']) and w['changed'] <= limit and
             (w['proposed'] == b['selected']) == (w['changed'] == 0), 'impossible filter receipt')
        counts[b['writer']] += w['changed']
    need((witness['original'] == trace['commands']) == (sum(counts.values()) == 0), 'inconsistent tape change')
    return dict(counts)


def switches(trace):
    blocks = trace['blocks']
    return sum(a['writer']=='skill' and b['writer']=='direct' for a,b in zip(blocks, blocks[1:]))


def outcome(row):
    own = row['assigned']
    result = {k:own[k] for k in ('strict','low_impact','released20','relation20','nominal20')}
    result['opposite'] = row['swapped_read_only']['strict']
    if row['axis']=='order':
        result.update(protected=bool(own['reference_ticks']), lost_first=own['lost_first'])
    else:
        result.update(protected=bool(own['other_ticks']), ever_lost=own['ever_lost'],
                      lost_at_end=own['lost_at_end'], final_gap_um=own['final_gap_um'])
    return result


def card(rows):
    keys = {(r['pair'],r['side']) for r in rows}
    starts = {p for p,_ in keys}
    need(starts and len(keys)==len(rows) and keys=={(p,i) for p in starts for i in (0,1)}, 'incomplete pairs')
    def totals(name):
        scores = [r[name] for r in rows]
        hits = {k:sum(x[k] for x in scores) for k in ('strict','low_impact','opposite','nominal20','protected')}
        hits['both'] = sum(all(r[name]['strict'] for r in rows if r['pair']==p) for p in starts)
        for k in ('ever_lost','lost_at_end','lost_first'):
            applicable = [x[k] for x in scores if k in x]
            hits[k] = [sum(applicable),len(applicable)] if applicable else None
        return hits
    changes = Counter((r['clean']['strict'],r['gain']['strict']) for r in rows)
    cells = {name:changes[key] for name,key in [('retained',(True,True)),('lost',(True,False)),
                                                  ('gained',(False,True)),('neither',(False,False))]}
    affected = Counter(direct=0, skill=0)
    for r in rows:
        affected.update(r['changed_ticks'])
    return dict(requests=len(rows), starts=len(starts), clean=totals('clean'), gain=totals('gain'),
                transitions=cells, matched_prefix=sum(r['matched_prefix'] for r in rows),
                unchanged_proposals=sum(r['unchanged_proposals'] for r in rows), changed_ticks=dict(affected))


def verify(cat, base, plan, pin, ev, seal):
    clean_plan, clean_pin, old, clean_seal = base
    check(cat, base, plan, pin)
    prior = h.verify(cat, clean_plan, clean_pin, old, clean_seal)
    need(digest(ev)==seal and set(ev)=={'plan','ledger','traces','proposals'} and ev['plan']==pin,
         'incorrect gain seal or plan')
    actor, ledger = plan['actor'], ev['ledger']
    report = pairs.score(cat, digest(actor), plan['ids'], plan['commitment'], ledger, digest(ledger))
    starts = {s['id']:s for s in pairs.select(cat, plan['ids'])}
    transport, rows = Counter(), []
    for a,b,x,y,t,u,w in zip(prior['report']['rows'], report['rows'], old['ledger']['records'], ledger['records'],
                              old['traces'], ev['traces'], ev['proposals'], strict=True):
        s = starts[b['pair']]
        transport.update(h.audit(s,actor,y,u))
        changes = audit_filter(y['binding'],u,w,actor['chunk'])
        need(all(x['binding'][k]==y['binding'][k] for k in x['binding'] if k!='key') and
             a['key']!=b['key'] and t['blocks'][0]['packet']==u['blocks'][0]['packet'], 'unpaired trial')
        prefix = x['signals'][:BEGIN]==y['signals'][:BEGIN] and all(
            m['packet']==n['packet'] for m,n in zip(t['blocks'],u['blocks'],strict=True) if m['at']<=BEGIN)
        same = w['original']==t['commands']
        need(same == all(p['proposed']==m['selected'] for p,m in zip(w['blocks'],t['blocks'],strict=True)),
             'inconsistent comparison with baseline proposals')
        rows.append(dict(pair=b['pair'], side=b['side'], axis=b['axis'], clean=outcome(a), gain=outcome(b),
                         matched_prefix=prefix, unchanged_proposals=same, changed_ticks=changes))
    def timing(total, data):
        return dict(total, switch_to_direct=sum(map(switches,data['traces'])),
                    wall_minus_sim_ns=total['wall_ns']-total['sim_ns'])
    return dict(protocol=VERSION,pin=pin,seal=seal,clock='lockstep',certified=False,card=card(rows),rows=rows,
                transport=dict(clean=timing(prior['transport'],old),gain=timing(transport,ev)),
                by_axis={axis:card([r for r in rows if r['axis']==axis]) for axis in report['axes']})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=('freeze','run','score'))
    parser.add_argument('--pairs-zip',type=Path)
    for name in ('clean-plan','clean-evidence','plan'):
        parser.add_argument('--'+name, required=True, type=Path)
    for name in ('clean-pin','clean-seal'):
        parser.add_argument('--'+name, required=True)
    parser.add_argument('--pin')
    for name in ('upper','skill','store','evidence','out'):
        parser.add_argument('--'+name, type=Path)
    parser.add_argument('--seal')
    a = parser.parse_args()
    import vla_diag_rua as rua
    cat = rua.catalog('pairs',a.pairs_zip)
    base = read(a.clean_plan), a.clean_pin, read(a.clean_evidence), a.clean_seal
    if a.command=='freeze':
        plan = freeze(cat,base)
        save(a.plan,plan)
        print(canonical(dict(pin=digest(plan),requests=len(plan['registration']['jobs']))))
        return
    plan = read(a.plan)
    check(cat,base,plan,a.pin)
    if a.command=='run':
        need(sys.flags.isolated and sys.flags.dont_write_bytecode and not sys.flags.no_site and
             a.upper and a.store and plan['actor']['upper'] != rua.PROBE, 'need -B -I, new adapter and store')
        from vla_diag_rua_gain_runtime import dispatch
        return dispatch(cat,base,plan,a.pin,a.store,a.upper,a.skill)
    need(a.evidence and a.seal, 'score needs evidence and seal')
    result = verify(cat,base,plan,a.pin,read(a.evidence),a.seal)
    if a.out:
        save(a.out,result)
    print(canonical(result))


if __name__=='__main__':
    main()
