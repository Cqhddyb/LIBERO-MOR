"""Read only: compare actual 460 continuations, not the better branch in hindsight."""
from collections import Counter
import live460 as record
from live460 import d, fixed, PHASES, HERE, need, digest, read

DESIGN = '548ba7813b485359b14222137c58072cca24d28c7002703359306442572e44cf'
LIVE = ('94ba2b6e34b1535f198cfaecf467cd808fb37f1f5e6ae60090e0a248c870878b',
        'e91988be20db386c0489307d264e6240d9e9e4ab971f43d1ff54beffaedd0231')
RELEASES = {
    'pilot': ('6149bef9c1888708b6d94a266de9cd4f9c1e17e6159945f2129953242c31d3b7',
              '2c5480787fa55d9fd3461cd946ce24f5bc14962f535410e1b80a51a359299422'),
    'rest': ('82bdbbe02ae6e43271b2747e8d01ddf694bf87250316c2a0dd67572aedc8511b',
             '3e1249fbd492f4684e2ec1d75d7beeef86fc483b28f943aa995ae3b23d57ef33')}


def clock(pieces, n, early):
    # Counter addition silently drops negative wall-minus-sim values; keep the signs.
    t = Counter()
    for part in pieces:
        t.update(part)
    need(n > 0 and t['episodes']==t['replays']==t['switch_to_direct']==n and
         t['ticks']==280*n and t['sim_ns']==14_000_000_000*n and
         t['blocks']==14*n==t['direct']+t['delegated'] and
         t['returned']==t['delegated']==t['actionable']==10*n-2*early and
         t['reads']==t['captures']+t['hits'] and t['captures']==28*n and t['hits']==2*t['delegated'] and
         t['wall_minus_sim_ns']==t['wall_ns']-t['sim_ns'] and t['wait_ns']==t['upper_ns']+t['skill_ns'] and
         t['wall_ns']==t['other_ns']+t['camera_ns']+t['wait_ns'], 'incomplete clock, camera or handback accounting')
    return dict(t, early_takeovers=early)


def combine(groups, controls, live, expected):
    """Join only after each independent receipt has passed the native reader."""
    baseline = [row for part in controls for row in part['rows']]
    rows = [row for part in live for row in part['rows']]
    def ids(items):
        return [(r['pair'],r['side']) for r in items]
    need(ids(rows)==ids(baseline)==ids(expected) and len(groups)==len(controls)==len(live), 'unmatched starts')
    for row,base in zip(rows,baseline,strict=True):
        for c in ('clean','half'):
            b = base[c]
            opts = row[c]['branch']
            need(opts['options']=={'keep':b['K']['strict'],'long':b['L']['strict']} and
                 opts['audit_only']=={'short':b['S']['strict']} and
                 opts['actual']==row[c]['outcome']['strict'], 'live result differs from fixed evidence')
    f = d.summarize(baseline)
    a = record.tally(rows, [j['request'] for j in expected])
    times = {}
    for c,name in (('clean','clean'),('half','gain')):
        n = len(rows)
        for arm in 'KSL':
            times[arm+'_'+c] = clock([part['timing'][arm][name] for part in controls],n,0 if arm=='K' else n)
        t = times['A_'+c] = clock([part['transport'][name] for part in live],n,a[c]['counts']['takeover'])
        t.update(roundtrip_ns=a[c]['wait']['sum_ns'],generation_ns=a[c]['generation']['sum_ns'])
        need(0 < t['generation_ns'] <= t['roundtrip_ns'] <= t['upper_ns'], 'model timing outside upper wait')
    return dict(protocol='paired-recovery-v1', design=DESIGN, phases=list(groups), starts=f['starts'],
                requests=len(expected), fixed=f, adaptive=a, transport=times, fixed_rows=baseline, live_rows=rows,
                fixed_reports=list(map(digest,controls)), live_reports=list(map(digest,live)))


def report(archive):
    ctx = record.locked(archive)
    need(digest(ctx[1])==DESIGN, 'unexpected design')
    controls, live, jobs = [], [], []
    for phase,signature in zip(PHASES,LIVE,strict=True):
        reg = read(HERE/(phase+'.release.json'))
        need(reg==fixed.verify_release(ctx[0][1],phase,reg['issuer']) and
             (digest(reg),digest(read(HERE/('live-'+phase+'.release.json'))))==RELEASES[phase], 'release drift')
        controls.append(d.check(ctx[0],phase))
        live.append(record.check(ctx,phase))
        need(digest(live[-1])==signature, 'changed live receipt')
        jobs.extend(d.resolve(ctx[0],phase,'A1')[1]['registration']['jobs'])
    return combine(PHASES,controls,live,jobs)


def card(result):
    adaptive = result['adaptive']
    # Do not remove rows from the native report or change the hash after writing it.
    live = {c:dict(adaptive[c], menu={k:v for k,v in adaptive[c]['menu'].items() if k!='rows'})
            for c in ('clean','half')}
    live.update({k:adaptive[k] for k in ('both_conditions','complete_starts')})
    return dict(panel='recovery',example=True,clock='lockstep',certified=False,
                protocol=result['protocol'],pin=DESIGN,report_sha256=digest(result),
                starts=result['starts'], requests=result['requests'],fixed=result['fixed'],adaptive=live,
                transport=result['transport'],new_model_calls=0,new_physical_trials=0,
                notice='Qwen3-VL-8B-Instruct + fitted skill. Matched development cases; not deployment Pace.')


def text_card(value):
    n = value['requests']
    a = value['adaptive']
    def rate(cell):
        return f"{cell['numerator']}/{cell['denominator']}" if cell['denominator'] else 'n/a'
    lines = [f"recovery | {value['starts']} starts, {n} instructions",value['notice'],
             'Strict per instruction: normal | half XYZ | both conditions']
    f = value['fixed']
    for k,label in [('K','Continue'),('S','Repeat 20 (audit only)'),('L','Repeat 40')]:
        scores = f['arms']
        lines.append(f"  {label}: {scores[k+'_clean']['strict']}/{n} | {scores[k+'_half']['strict']}/{n} | "
                     f"{f['both_conditions'][k]}/{n}")
    lines.append(f"  Live decision: {a['clean']['counts']['strict']}/{n} | {a['half']['counts']['strict']}/{n} | "
                 f"{a['both_conditions']}/{n}")
    lines.append(f"Both directions in both conditions: {a['complete_starts']}/{value['starts']} starts")
    for c in ('clean','half'):
        m = a[c]['menu']
        missed = m['outcomes']
        t = value['transport']['A_'+c]
        lines.extend([f"{c}: rescued {rate(m['rescue'])}, harmed {rate(m['harm'])}, "
                      f"early takeover {t['early_takeovers']}/{n}",
                      f"  Failed with a successful option {missed['choice_miss']}; only audit action worked "
                      f"{missed['outside_menu']}; none worked {missed['unresolved']}",
                      f"  Returns {t['returned']}/{t['delegated']}; captures {t['captures']}, cache hits {t['hits']}; "
                      f"replays {t['replays']}/{n}",
                      f"  Wall {t['wall_ns']/1e9:.3f}s, simulated {t['sim_ns']/1e9:.3f}s; "
                      f"policy wait {t['wait_ns']/1e9:.3f}s including model round trips {t['roundtrip_ns']/1e9:.3f}s"])
    return '\n'.join(lines)
