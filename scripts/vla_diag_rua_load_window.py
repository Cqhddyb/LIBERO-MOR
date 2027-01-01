"""Read-only post-hand-back card for the lockstep Atlas lift host. No dispatch."""
import argparse
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import vla_diag_rua_lift as host
from vla_diag_rua_lift import canonical, digest, need, read, save

VERSION = 'atlas-lift-direct-window-v1'
WIDTH = 10
EXAMPLES = {
    '439': ('codex-439-rua-loaded-handback', '48bfa7530bb9897a2ed31fc464bba14b00c1e019572428848b45ec0ba27ca2c9',
            'ca8d4bbb4a434b7a89269543cfcf2cbd8380bc2cf7c6d68842f70a5d17f89cea'),
    '441': ('codex-441-rua-grip-fallback', '4d74a4cdd57b67a6965183ae9ef7f12b176c21ecf8367436716e892312a1b75e',
            '961963e177b62d35acd872ef7e737ae7c7572a5960359f3a43573ed4b5200d59')}


def events(signals, role, blocks, h):
    """Inputs are already verified. Follow one load, not a later regrasp in the same window."""
    obj = role//2
    out = []
    for k in range(1, len(blocks)):
        if blocks[k-1]['writer'] != 'skill' or blocks[k]['writer'] != 'direct':
            continue
        end = k*h  # one-based last skill tick; also zero-based first new sample
        if not host.load(signals[end-1], obj):
            continue
        seen, reason, exit_at = 0, None, None
        outcome = 'still_loaded'
        for offset in range(WIDTH):
            pos = end+offset
            if pos >= len(signals):
                reason = 'end_of_budget'
                break
            if blocks[pos//h]['writer'] != 'direct':
                reason = 'redelegated'
                break
            seen += 1
            row = signals[pos]
            if exit_at is not None or host.load(row, obj):
                continue
            exit_at = offset+1
            if row[14] & (1 << obj):
                outcome = 'supported'
            elif row[obj*4+2] <= 10000:
                outcome = 'near_table'
            else:
                outcome = 'high_loss'
        out.append(dict(last_skill_tick=end, observed=seen, censored=reason, first_exit_offset=exit_at,
                        observed_outcome=outcome, first_exit_tick=None if exit_at is None else end+exit_at))
    return out


def summary(items):
    full = [e for e in items if e['censored'] is None]
    lost = [e['first_exit_offset'] for e in full if e['observed_outcome'] == 'high_loss']
    n = len(full)
    return dict(loaded=len(items), observed=n, censored=len(items)-n,
                redelegated=sum(e['censored'] == 'redelegated' for e in items),
                end_of_budget=sum(e['censored'] == 'end_of_budget' for e in items),
                loss_seen_in_censored=sum(e['censored'] is not None and e['observed_outcome'] == 'high_loss' for e in items),
                immediate=lost.count(1), delayed=len(lost)-lost.count(1), high_loss=len(lost),
                high_loss_rate=len(lost)/n if n else None,
                **{key:sum(e['observed_outcome'] == key for e in full) for key in ('supported','near_table','still_loaded')})


def card(cat, plan, pin, ev, seal):
    result = host.verify(cat, plan, pin, ev, seal)
    rows = []
    for r, unit in zip(result['rows'], ev['units'], strict=True):
        obs = events(unit['record']['signals'], r['role'], unit['trace']['blocks'], plan['actor']['chunk'])
        need([e['last_skill_tick'] for e in obs] == [e['end'] for e in r['handbacks'] if e['loaded'] and e['next'] == 'direct'],
             'handoff attribution differs from host')
        rows.append(dict(group=r['quartet'], role=r['role'], events=obs))
    panel = result['card']
    return dict(version=VERSION, plan=pin, seal=seal, certified=False, horizon_ticks=WIDTH, sim_hz=20,
                requests=len(rows), returned=panel['returned'], switched=panel['next_direct'],
                not_loaded_target=panel['next_direct']-panel['loaded_takeovers'],
                all_events=summary([e for r in rows for e in r['events']]),
                first_per_episode=summary([r['events'][0] for r in rows if r['events']]), rows=rows)


def example(cat):
    results = {}
    for number, (name, release, seal) in EXAMPLES.items():
        base = SCRIPTS.parent/'experiments/shared'/name
        order, report = read(base/'release.json'), read(base/'report.json')
        need(digest(order) == release and digest(report) == seal and report['release'] == release, 'different study')
        for mode, plan in order['plans'].items():
            ev = host.ref.ref.read(base/(mode+'.json.gz'))
            expected = report['seals'][mode] if number == '439' else report['routes'][mode]['seal']
            results[number+'-'+mode] = card(cat, plan, digest(plan), ev, expected)
    return results


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--example', action='store_true')
    mode.add_argument('--batch', nargs=4, metavar=('PLAN','PIN','EVIDENCE','SEAL'))
    cli.add_argument('--out', type=Path)
    cli.add_argument('--expect')
    a = cli.parse_args()
    cat = host.catalog()
    if a.example:
        output = example(cat)
    else:
        filename, pin, data, seal = a.batch
        path = Path(data)
        ev = host.ref.ref.read(path) if path.suffix == '.gz' else read(path)
        output = {'submitted':card(cat, read(Path(filename)), pin, ev, seal)}
    if a.expect:
        need(digest(output) == a.expect, 'report differs')
    if a.out:
        save(a.out, output)
    for label, c in output.items():
        x = c['all_events']
        rate = f"{x['high_loss']}/{x['observed']}" if x['observed'] else 'NA (no complete loaded windows)'
        print(label, 'returned:', c['returned'], 'direct:', c['switched'], 'loaded:', x['loaded'],
              'censored:', x['censored'], 'high loss:', rate, 'immediate:', x['immediate'], 'delayed:', x['delayed'])
    print('card', digest(output))


if __name__ == '__main__':
    main()
