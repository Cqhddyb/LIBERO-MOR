"""One entry for Atlas continuous Direct/Hybrid policies. Start with `example` (CPU only)."""
import argparse
from contextlib import contextmanager
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

SCRIPTS = Path(__file__).resolve().parent
SHARED = SCRIPTS.parent/'experiments/shared'
sys.path.insert(0,str(SCRIPTS))
import vla_diag_contact_host as contacts
import vla_diag_pair_host as pairs
from vla_diag_pair_host import canonical, digest, need, read, save, source

PROBE = '184d649ed14f4f8a04f5149859f8bacd47eb80b1c13d722a04f208e9c2d40376'
HOSTS = {'contacts':contacts, 'pairs':pairs}
EXAMPLES = {
    'contacts': ('codex-412-atlas-contact-hybrid-host/transport',
                 'e1e2827af50137c70ede700c669c83fa9f2339113c1fc488d29e4ccede9935d5',
                 '4fa16395f661a7c794c1eedf9428f8fde9dffaae33624a1ece4dbdaa3d5ef200'),
    'pairs': ('codex-403-atlas-paired-hybrid-host/pilot',
              '0e8287b22194b68f17f2beb919c6affdfd7333b88b0efda5e1e1a89afd4fd361',
              'ca94c868f5d7f7e5fd59e3c3d93f213551012b8e0a283f9d38b2943e1b082f32')}


@contextmanager
def archive402(archive=None):
    if archive is not None:
        yield archive
        return
    # Rebuild from Git with the same reader. Never execute user-provided archive contents.
    import bundle402
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/'pairs.zip'
        path.write_bytes(bundle402.payload()[0])
        yield path


def catalog(panel,archive=None):
    if panel=='contacts':
        need(archive is None,'--pairs-zip is only valid for pairs')
        return contacts.catalog()
    need(panel=='pairs','unknown panel')
    with archive402(archive) as path:
        return pairs.catalog(path)


LIVE_REPORT = 'fde44eba7d86b084d179bdcc56714b1172ca921f8f74b104ed11cf8f20273222'


def live_example(archive=None,output=None):
    """Verify measured in-loop decisions, not a new panel or an inference endpoint."""
    sys.path.insert(0,str(SHARED/'codex-413-rua-live-takeover'))
    import live413
    with archive402(archive) as path:
        data = live413.locked(path)
        parts = [live413.check(data,k) for k in ('pilot','rest')]
    report = live413.summarize([r for part in parts for r in part['rows']])
    need(digest(report)==LIVE_REPORT,'live result differs from the independent release')
    if output:
        save(output,report)
    return dict(panel='live',example=True,clock='lockstep',certified=False,
                protocol=data[1]['config']['version'],pin=digest(data[1]),report_sha256=LIVE_REPORT,
                notice='Qwen3-VL-8B-Instruct | One progress judgment per episode. Not real-time Pace.',
                outcomes={k:report[k] for k in ('starts','requests','episodes','stats','by_statement',
                                               'paired_decision','paired_completion')},
                exchange=report['exchange'],transport=report['transport'])


def route(plan,pin):
    need(digest(plan)==pin,'wrong plan pin')
    if plan.get('protocol')==contacts.VERSION and 'registration' not in plan:
        return 'contacts'
    if plan.get('actor',{}).get('protocol')==pairs.VERSION and 'protocol' not in plan:
        return 'pairs'
    raise ValueError('unknown or mixed control protocols')


def inventory(cat):
    starts = cat['starts']
    return dict(catalog=digest(cat),starts=len(starts),requests=sum(len(s['requests']) for s in starts),
                work_surfaces=len({s['room'] for s in starts}),
                meanings=len({tuple(m) for s in starts for m in s['meanings']}),
                groups=[dict(id=s['id'],axis=s.get('axis','count'),surface=s['room'],
                             objects=s['items'],meanings=s['meanings'],ticks=s['ticks']) for s in starts])


def summary(panel,result,ev):
    """Display a shared transport vocabulary; task judges and denominators remain separate."""
    t = result['transport']
    switches = sum(a['writer']=='skill' and b['writer']=='direct' for trace in ev['traces']
                   for a,b in zip(trace['blocks'],trace['blocks'][1:]))
    need(t['episodes']==t['replays'] and t['delegated']==t['returned'] and
         switches<=t['actionable']<=t['returned'] and t['reads']==t['captures']+t['hits'] and
         t['wall_ns']==t['camera_ns']+t['wait_ns']+t['other_ns'] and
         t['wait_ns']==t['upper_ns']+t['skill_ns'],'invalid transport counts or clocks')
    if panel=='contacts':
        c = result['card']
        need(switches==t['switch_to_direct'],'different switching count')
        outcomes = {k:c[k] for k in ('requests','strict','inclusive','limited_brush','nominal_only',
                                     'both_counts','both_objects','meanings_any','meanings_all','meanings')}
        outcomes['all_in_group'] = [c['all_four'],c['quartets']]
    else:
        report = result['report']
        axes = report['axes']
        outcomes = {k:sum(a[k] for a in axes.values()) for k in ('requests','strict','low_impact','opposite')}
        outcomes.update(all_in_group=[sum(a['both'] for a in axes.values()),len(report['pairs'])],
                        meanings=report['inventory']['meanings'],by_axis=axes)
    need(t['episodes']==outcomes['requests'],'wrong denominator')
    transport = {k:t[k] for k in ('episodes','ticks','replays','direct','delegated','returned','actionable',
                                   'reads','captures','hits','wall_ns','sim_ns','upper_ns','skill_ns','camera_ns',
                                   'wait_ns','other_ns','replay_ns')}
    transport.update(switch_to_direct=switches,wall_minus_sim_ns=t['wall_ns']-t['sim_ns'])
    return dict(panel=panel,protocol=result['protocol'],pin=result['pin'],seal=result['seal'],
                report_sha256=digest(result),clock='lockstep',certified=False,outcomes=outcomes,transport=transport)


def score(plan,pin,evidence,seal,archive=None,output=None):
    panel = route(plan,pin)
    need(digest(evidence)==seal,'wrong evidence seal')
    cat = catalog(panel,archive)
    result = HOSTS[panel].verify(cat,plan,pin,evidence,seal)
    short = summary(panel,result,evidence)
    if output:
        save(output,result)
    return short


def execute(plan,pin,upper,skill,store,archive=None):
    panel = route(plan,pin)
    actor = plan['actor']
    need(source(upper)==actor['upper'] and (source(skill) if skill else None)==actor['skill'],
         'actor mismatch: use the registered adapters')
    need(actor['upper']!=PROBE, 'published transport probe is score-only; do not reissue it')
    cat = catalog(panel,archive)
    HOSTS[panel].check_plan(cat,plan,pin)
    if panel=='pairs':
        from vla_diag_pair_runtime import dispatch
    else:
        from vla_diag_contact_runtime import dispatch
    dispatch(cat,plan,pin,store,upper,skill)


def text_card(card):
    o,t = card['outcomes'],card['transport']
    n = o['requests']
    seconds = lambda name:t[name+'_ns']/1e9
    lines = [f"{card['panel']} | {card['clock']} | {card['protocol']}"]
    if card['example']:
        lines.append(card['notice'])
    if card['panel']=='live':
        normal,stalled = (o['stats'][k] for k in ('clean','stall'))
        won,available = stalled['rescue']
        lost,at_risk = normal['damage']
        lines.extend([f"Strict: normal {normal['strict']}/{n}, stalled {stalled['strict']}/{n}   "
                      f"Both conditions: {o['paired_completion']['requests']}/{n} requests",
                      f"Rescued: {won}/{available}   Damaged: {lost}/{at_risk}   "
                      f"Early takeovers: {t['early_takeover']}/{o['episodes']}",
                      f"Model round trips inside worker wait: {seconds('model_wait'):.3f}s   "
                      f"P95: {card['exchange']['p95_ns']/1e9:.3f}s"])
    else:
        both,total = o['all_in_group']
        lines.append(f"Strict: {o['strict']}/{n} ({o['strict']/n:.1%})   Complete groups: {both}/{total}")
        if card['panel']=='contacts':
            lines.append(f"Including brief brushes: {o['inclusive']}/{n}   Terminal pass but strict fail: {o['nominal_only']}/{n}")
            lines.append(f"Meanings passing at least once: {o['meanings_any']}/{o['meanings']}   On every tested start: "
                         f"{o['meanings_all']}/{o['meanings']}")
        else:
            lines.append(f"Low impact: {o['low_impact']}/{n}   Other instruction passed instead: {o['opposite']}/{n}")
    lines.extend([f"Direct blocks: {t['direct']}   Delegations: {t['delegated']}   Returned: {t['returned']}   "
                  f"Budget left: {t['actionable']}   Next block direct: {t['switch_to_direct']}",
                  f"RGB requests: {t['reads']}   Captures: {t['captures']}   Cache hits: {t['hits']}",
                  f"Wall: {seconds('wall'):.3f}s   Simulated: {seconds('sim'):.3f}s   "
                  f"Worker wait: {seconds('wait'):.3f}s   Camera: {seconds('camera'):.3f}s",
                  f"Physical ticks: {t['ticks']}   Replay receipts: {t['replays']}/{t['episodes']}",
                  'Report SHA-256: '+card['report_sha256']])
    return '\n'.join(lines)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest='cmd',required=True)
    show = commands.add_parser('list',help='enumerate complete qualified groups')
    ex = commands.add_parser('example',help='audit a transport control or a measured in-loop example')
    f = commands.add_parser('freeze',help='write a new native plan without importing a policy')
    r = commands.add_parser('run',help='execute an audited local adapter once (real simulation)')
    s = commands.add_parser('score',help='verify a full receipt from its independent pin and seal')
    for x in (show,ex,f,r,s):
        x.add_argument('--pairs-zip',type=Path,help='optional verified 402 cache for pairs or example live')
    show.add_argument('panel',choices=HOSTS,nargs='?',default='contacts')
    ex.add_argument('panel',choices=(*HOSTS,'live'),nargs='?',default='contacts')
    f.add_argument('panel',choices=HOSTS)
    scope = f.add_mutually_exclusive_group(required=True)
    scope.add_argument('--group',action='append',help='complete group ID (repeatable)')
    scope.add_argument('--all',action='store_true')
    f.add_argument('--chunk',type=int,required=True)
    f.add_argument('--config',required=True,help='SHA-256 of the independently verified policy configuration')
    for x in (f,r):
        x.add_argument('--upper',type=Path,required=True)
        x.add_argument('--skill',type=Path)
    for x in (f,r,s):
        x.add_argument('--plan',type=Path,required=True)
    for x in (r,s):
        x.add_argument('--pin',required=True)
    for x in (s,ex):
        x.add_argument('--text',action='store_true',help='readable summary instead of JSON')
        x.add_argument('--out',type=Path,help='also write full native report; will not overwrite')
    r.add_argument('--store',type=Path,required=True)
    s.add_argument('--evidence',type=Path,required=True)
    s.add_argument('--seal',required=True)
    a = p.parse_args(argv)
    if a.cmd=='list':
        answer = inventory(catalog(a.panel,a.pairs_zip))
    elif a.cmd=='example' and a.panel=='live':
        answer = live_example(a.pairs_zip,a.out)
    elif a.cmd=='freeze':
        cat = catalog(a.panel,a.pairs_zip)
        plan = HOSTS[a.panel].freeze(cat,a.group,source(a.upper),source(a.skill) if a.skill else None,a.config,a.chunk)
        save(a.plan,plan)
        answer = dict(panel=a.panel,pin=digest(plan),groups=len(plan['ids']),requests=len(plan.get('registration',plan)['jobs']))
    elif a.cmd=='run':
        need(not sys.flags.no_site and sys.flags.isolated and sys.flags.dont_write_bytecode,
             'run needs python -B -I with site packages; omit -S')
        return execute(read(a.plan),a.pin,a.upper,a.skill,a.store,a.pairs_zip)
    else:
        if a.cmd=='example':
            name,a.pin,a.seal = EXAMPLES[a.panel]
            a.plan,a.evidence = (SHARED/(name+suffix) for suffix in ('.json','.json.gz'))
        doc = contacts.ref.read(a.evidence) if a.evidence.suffix=='.gz' else read(a.evidence)
        plan = read(a.plan)
        answer = score(plan,a.pin,doc,a.seal,a.pairs_zip,a.out)
        answer['example'] = plan['actor']['upper']==PROBE
        if answer['example']:
            answer['notice'] = 'Fixed transport control. Not a model score.'
    print(text_card(answer) if getattr(a,'text',False) else canonical(answer))


if __name__=='__main__':
    try:
        main()
    except (ValueError,KeyError,TypeError,IndexError,OSError) as err:
        raise SystemExit(f'RUA: {err}') from err
