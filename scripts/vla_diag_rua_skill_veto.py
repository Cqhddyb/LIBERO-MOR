"""Paired skill-veto diagnostic. No robot, policy, network or simulator calls."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

MODES = ('raw', 'advised')
CONTROLS = ('approve_all', 'veto_all', 'hold_all', 'open_all', 'follow_tool')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def question(instruction, proposed_hold, advice=None):
    """Only an instruction, a skill proposal and optionally an RGB tool recommendation."""
    require(type(instruction) is str and instruction.strip() and instruction.isascii() and
            '\n' not in instruction and '\r' not in instruction, 'expected one instruction')
    require(type(proposed_hold) is bool and (advice is None or type(advice) is bool), 'bad action')
    def label(hold):
        return 'HOLD' if hold else 'OPEN'
    tip = '' if advice is None else f'Front camera tool recommendation (may be wrong): {label(advice)}.\n'
    return (f'User: {instruction}.\nYou supervise a robot holding the requested object. Images in order: '
            'front at the original grasp before lifting, front now, wrist now. The skill has returned control. '
            'For the next 40 ticks, HOLD keeps the gripper closed and OPEN releases the object. '
            'Use HOLD while the object is raised and OPEN when it is back near its original height. '
            'Arm motion and time are the same for either choice.\n'
            f'{tip}Skill proposal: {label(proposed_hold)}.\nShould you approve the proposal? '
            'Return only {"feedback":true} to approve or {"feedback":false} to take over and do the opposite. '
            'No explanation or Markdown.')


def decide(proposed_hold, approve, hold_ok, open_ok):
    """Lookup one decision at the same prefix. Both/neither are not rescue opportunities."""
    require(all(type(v) is bool for v in (proposed_hold, approve, hold_ok, open_ok)), 'Boolean only')
    direct, opposite = (hold_ok, open_ok) if proposed_hold else (open_ok, hold_ok)
    opportunity = ('risk' if direct else 'rescue') if direct != opposite else ('both' if direct else 'neither')
    return dict(approve=approve, hold=proposed_hold == approve, opportunity=opportunity,
                strict_lookup=direct if approve else opposite)


def compare(cases):
    """Each case is one hand-back point. A/B actions use the *same* two measured continuations."""
    groups = {}
    for c in cases:
        ident = (c['start'], c['role'], c['state'])
        require(type(c['start']) is int and type(c['role']) is int and c['state'] in ('H','L') and
                ident not in groups, 'invalid or duplicate point')
        require(type(c['advice']) is bool and set(c['strict']) == {'H','L'} and set(c['answers']) == set(MODES)
                and all(set(v) == {'H','L'} for v in c['answers'].values()), 'incomplete alternatives')
        groups[ident] = c
    requests = sorted({(s, j) for s, j, _ in groups})
    starts = sorted({s for s, _ in requests})
    require(requests and len(groups) == 2 * len(requests), 'missing hand-back point')
    rows = []
    for (start, role, state), c in sorted(groups.items()):
        for proposal in ('H','L'):
            hold = proposal == 'H'
            votes = {m:c['answers'][m][proposal] for m in MODES}
            votes.update(approve_all=True, veto_all=False, hold_all=hold, open_all=not hold,
                         follow_tool=hold == c['advice'])
            outcomes = {m:decide(hold, v, c['strict']['H'], c['strict']['L']) for m, v in votes.items()}
            rows.append(dict(start=start, role=role, state=state, proposal=proposal,
                             advice_hold=c['advice'], decisions=outcomes))

    def stats(mode):
        values = [r['decisions'][mode] for r in rows]
        opportunity = Counter(d['opportunity'] for d in values)
        def selected(name):
            return sum(d['strict_lookup'] for d in values if d['opportunity'] == name)
        # Pairs in order: proposed HOLD, then proposed OPEN, never two new rollouts.
        patterns = Counter()
        pairs = {}
        for key, a, b in zip(sorted(groups), values[::2], values[1::2], strict=True):
            pairs[key] = a['strict_lookup'] and b['strict_lookup']
            patterns[''.join('A' if d['approve'] else 'V' for d in (a,b))] += 1
        all_four = {(s,j):all(pairs[s,j,k] for k in ('H','L')) for s,j in requests}
        return dict(n=len(rows), approved=sum(d['approve'] for d in values), vetoed=sum(not d['approve'] for d in values),
                    hold=sum(d['hold'] for d in values), strict_lookup=sum(d['strict_lookup'] for d in values),
                    at_risk=opportunity['risk'], harmed=opportunity['risk']-selected('risk'),
                    rescuable=opportunity['rescue'], rescued=selected('rescue'),
                    both=opportunity['both'], neither=opportunity['neither'],
                    approval_pairs={k:patterns[k] for k in ('AA','AV','VA','VV')},
                    action_changes=patterns['AA']+patterns['VV'], both_proposals=sum(pairs.values()),
                    high_both=sum(v for k,v in pairs.items() if k[2]=='H'),
                    low_both=sum(v for k,v in pairs.items() if k[2]=='L'),
                    all_four=sum(all_four.values()), full_starts=sum(all(v for k,v in all_four.items() if k[0]==s)
                                                                      for s in starts))

    def shifts(selected):
        changes = Counter()
        for r in selected:
            a, b = (r['decisions'][m] for m in MODES)
            changes[str(int(a['strict_lookup']))+str(int(b['strict_lookup']))] += 1
            changes['flips'] += a['hold'] != b['hold']
            changes['raw_agree'] += a['hold'] == r['advice_hold']
            changes['advised_agree'] += b['hold'] == r['advice_hold']
        return dict(n=len(selected), gained=changes['01'], lost=changes['10'], both_pass=changes['11'],
                    both_fail=changes['00'], action_flips=changes['flips'], raw_agree=changes['raw_agree'],
                    advised_agree=changes['advised_agree'])
    def advised_opp(row):
        return row['decisions']['follow_tool']['opportunity']
    # Risk/rescue is relative to the *proposal*. Classify advice by its own branch outcome instead.
    summary = dict(starts=len(starts), requests=len(requests), points=len(groups),
                   modes={m:stats(m) for m in MODES}, controls={m:stats(m) for m in CONTROLS},
                   add_advice=shifts(rows), by_start={str(s):shifts([r for r in rows if r['start']==s]) for s in starts},
                   tool_wrong=shifts([r for r in rows if advised_opp(r) in ('risk','rescue')
                                      and not r['decisions']['follow_tool']['strict_lookup']]),
                   tool_right=shifts([r for r in rows if advised_opp(r) in ('risk','rescue')
                                      and r['decisions']['follow_tool']['strict_lookup']]))
    return dict(summary=summary, rows=rows)


def load_ledger(path):
    def unique(items):
        obj = dict(items)
        require(len(obj)==len(items), 'duplicate JSON field')
        return obj
    with path.open('rb') as f:
        data = f.read(65537)
    require(len(data)<=65536, 'answer file too large')
    return json.loads(data.decode('utf8'), object_pairs_hook=unique)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('command', choices=('example','score'))
    ap.add_argument('--ledger', type=Path)
    ap.add_argument('--actor')
    ap.add_argument('--seal')
    ap.add_argument('--full', action='store_true')
    args = ap.parse_args()
    study = Path(__file__).resolve().parents[1]/'experiments/shared/codex-458-rua-skill-veto'
    sys.path.insert(0, str(study))
    import score458 as reader
    if args.command == 'example':
        if any(v is not None for v in (args.ledger,args.actor,args.seal)):
            ap.error('example takes no submissions')
        report = reader.check()
    else:
        if not (args.ledger and args.actor and args.seal):
            ap.error('score requires --ledger, --actor and --seal')
        report = reader.external(reader.audit.verify(), load_ledger(args.ledger), args.actor, args.seal)
    if not args.full:
        report = {k:v for k,v in report.items() if k!='rows'}
    print(json.dumps(report, sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
