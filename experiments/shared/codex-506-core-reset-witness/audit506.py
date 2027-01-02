"""Standard library check; no reader imports, no simulator, no private files."""
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
S = HERE.parent


def check(ok):
    if not ok:
        raise ValueError('cross-interface reset recount failed')


def digest(obj):
    return sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def read(path,key=None):
    raw = (S/path).read_bytes().replace(b'\r\n',b'\n')
    if key is not None:
        check(sha256(raw).hexdigest()==key)
    return json.loads(raw)


def tally(bits):
    return dict(n=len(bits),exact=bits.count(True) if bits else None)


def by_slot(d,slot):
    grouped = {}
    for k,v in d.items():
        check(grouped.setdefault(slot[k],v)==v)
    return grouped


def intersection(x,y):
    return tally([x[k]==y[k] for k in x.keys() & y.keys()])


def verify(report):
    f = read(HERE/'matches.json','9efd7a994bd17af88cb4fac427a20fd28dda84fb283182576fab2ef95b153bd5')
    manifest = read('vla-diag-four-suite-core-probes/manifest_vla_diag_core_v1.json',
                    '8fd71c1da21d201215eada5bb64d7fe5bd855707df24a4a3e6bc2570872bf745')
    eps = {e['episode_id']:e for e in manifest['episodes']}
    slot = {k:(e['task_uid'],e['init_index'],e['probe'] in ('C1_spatial','C1C2_swapped_B')) for k,e in eps.items()}
    clean, moved, tool, cpu = {},{},{},{}
    tasks = read('vla-diag-four-suite-core-probes/feasibility_audit_summary.json',
                 '12dfc45699ebba92aa8688536a9688c70d799805bcb2eeaf10e8846b5b162259')['tasks']
    for t in tasks:
        clean[t['task_uid']+'__init0__s0'] = t['s0_init0_handover_sha256']
        if t['c1_init0_handover_sha256']:
            moved[t['task_uid']+'__init0__C1_spatial'] = t['c1_init0_handover_sha256']
    traces = read('codex-024-rua/pairs.json','567473b7f1adaf3c9b1b73c03443cd2f4c6bbf447eee1a93ac1064fc72f2b816')['rows']
    for track in ('lockstep','pace_budgeted_realtime'):
        group = {r['episode_id']:r['handover'] for r in traces if r['track']==track}
        check(len(group)==39 and len(traces)==78 and (not tool or tool==group))
        tool = group
    for phase in ('pilot','remaining'):
        for r in read('codex-487-core-long-request-controls/'+phase+'.json')['rows']:
            cpu[r['task']+'__init'+str(r['slot'])+'__s0'] = r['handover']
    refs = dict(feasible_clean=clean,feasible_c1=moved,tool=tool,fixture=cpu)
    checks = [[n,[[k,d[k]] for k in eps if k in d]] for n,d in refs.items()]
    check([len(v) for v in refs.values()]==[20,11,39,10] and len(by_slot(tool,slot))==24)
    check(digest([f['order'],next(iter(eps)),checks])==f['references'])
    ext = read('codex-030-benchmark-execution/external_core.json',
               '18bd9dbf4eea0400acab71f7468aa215e7835be95550e07372f37002081043af')
    public = dict(refs,external_03=dict(zip(eps,ext['handover_by_index'],strict=True)))
    for mid in ('tbdvla','molmoact2_libero'):
        h = read('codex-024-b3/ten_policy/gate03_'+mid+'.json')['handover_state_sha256']
        public[mid] = {next(iter(eps)):h}
    pairs = {x+'/'+y:dict(conditions=intersection(public[x],public[y]),
                         starts=intersection(by_slot(public[x],slot),by_slot(public[y],slot)))
             for x,y in combinations(public,2)}
    models = {}
    for m,r in zip(f['order'],f['rows'],strict=True):
        check(len(r)==81 and all(type(v) is bool for v in r))
        out = models[m] = dict(own_gate=r[0])
        for (name,items),lo,hi in zip(checks,[1,21,32,71],[21,32,71,81],strict=True):
            bits = dict(zip((k for k,_ in items),r[lo:hi],strict=True))
            def counts(tbl):
                return dict(conditions=tally(list(tbl.values())),starts=tally(list(by_slot(tbl,slot).values())))
            out[name] = counts(bits)
            if lo==32:
                out['tool_by_task'] = {t:counts({k:v for k,v in bits.items() if slot[k][0]==t})
                                       for t in {slot[k][0] for k in bits}}
                out['tool_by_probe'] = {p:tally([v for k,v in bits.items() if eps[k]['probe']==p])
                                        for p in {eps[k]['probe'] for k in bits}}
    result = dict(schema='same-key-handover-audit-v1',proof=digest(f),own_gates=tally([r[0] for r in f['rows']]),
                  tool_tracks=dict(conditions=len(tool),starts=len(by_slot(tool,slot)),both_equal=True),
                  models=models,public_intersections=pairs,new_policy_trials=0,native_pace_checked=False)
    check(digest(report)==digest(result))


if __name__=='__main__':
    verify(read(HERE/'report.json'))
    print('Verified every Gate bit, reference, repeated layout and per-task/per-probe count from public records.')
