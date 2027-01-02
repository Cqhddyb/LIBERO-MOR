"""Read-only reports for the Core recovery clock. See vla_diag_recovery_clock.py."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import re

import vla_diag_recovery_clock as clock
from vla_diag_compare import paired
from vla_diag_stages import need, observe


@dataclass(frozen=True)
class Trial:
    task: str
    clean: dict
    shift: dict
    slip: dict
    xy: tuple | None
    stable_shift: bool
    trigger: int | None
    drop: bool
    grip: bool
    lift: bool
    delay: int | None
    horizon: int

    @property
    def exposed(self):
        return self.xy is not None and self.drop

    @property
    def joint(self):
        return all(run['strict'] for run in (self.clean, self.shift, self.slip))

    def at(self, budget):
        need(self.drop, 'not a confirmed drop')
        return clock.recovery_at(self.horizon, self.trigger, self.delay, budget)


def trial(specs, events, slip_events, supplement):
    """Shared decode path for verified local rows and verified archival projections."""
    need(type(supplement) is list and len(supplement) == 8, 'wrong physical projection')
    same, step, xy, stable, delay, *flags = supplement
    need(same is True, 'unmatched initial state')
    clean, shift, slip = specs
    clock.shift_fields(shift, dict(c3a_trigger_step=step, c3a_triggered=step is not None,
                                  c3a_applied_shift=xy, c3a_regrasp_after_shift=stable))
    horizon = slip['max_steps']
    trigger, drop, grip, lift, _ = clock.slip_fields(horizon, dict(slip_events, c3b_reaction_steps=delay))
    ends = []
    for event, pair in zip(events, flags, strict=True):
        need(type(pair) is list and len(pair) == 2 and all(type(x) is bool for x in pair), 'side flags')
        relaxed, other = pair
        need(not event['strict'] or relaxed, 'strict without relaxed')
        need(not relaxed or event['strict'] or event['endpoint_contact'], 'relaxed without goal')
        ends.append(dict(event, relaxed_only=relaxed and not event['strict'], other_run3=other))
    need(not stable or ends[1]['bilateral'], 'stable grasp flag without tracked grasp')
    need(trigger is None or ends[2]['bilateral'], 'slip without a stable target grasp')
    return Trial(clean['task_uid'], *ends, tuple(xy) if xy else None, stable, trigger,
                 drop, grip, lift, delay, horizon)


def endpoints(runs):
    names = ('strict', 'lost', 'followed', 'strict20', 'strict20_then_lost', 'endpoint_contact',
             'relaxed_only', 'other_run3')
    return dict(n=len(runs), **{k: sum(x[k] for x in runs) for k in names},
                strict_and_other_run3=sum(x['strict'] and x['other_run3'] for x in runs))


def clock_counts(drops, budget):
    flags = [x.at(budget) for x in drops]
    hit, missed, censored, full = [sum(r[k] for r in flags) for k in ('hit', 'missed', 'censored', 'full')]
    need(hit + missed + censored == len(drops), 'budget partition')
    restricted = [r for r in flags if r['full']]
    return dict(confirmed=len(drops), hit=hit, observed_miss=missed, censored=censored,
                full=full, hit_full=sum(r['hit'] for r in restricted),
                before_or_at_release=sum(x.delay is not None and x.delay <= 0 for x in drops))


def cells(rows):
    # Count contacts and lost endpoints separately; they can refer to the same trial.
    return dict(n=len(rows), clean=sum(x.clean['strict'] for x in rows),
                shift=sum(x.shift['strict'] for x in rows), slip=sum(x.slip['strict'] for x in rows),
                delivered=sum(x.xy is not None for x in rows), confirmed=sum(x.drop for x in rows),
                three_strict=sum(x.joint for x in rows), both_exposures=sum(x.exposed for x in rows),
                exposed_clean=sum(x.exposed and x.clean['strict'] for x in rows),
                exposed_three_strict=sum(x.exposed and x.joint for x in rows))


def individual(panel):
    rows = list(panel.values())
    moved = [x for x in rows if x.xy is not None]
    fired = [x for x in rows if x.trigger is not None]
    drops = [x for x in rows if x.drop]
    tasks = sorted({x.task for x in rows})
    by_task = {t: cells([x for x in rows if x.task == t]) for t in tasks}
    def subset(group):
        return endpoints([x.slip for x in group])
    def comparison(name):
        return paired((x.clean['strict'], getattr(x, name)['strict']) for x in rows)
    return dict(
        overall=cells(rows), by_task=by_task,
        exposed_three_strict_tasks_at_least_1_to_5=[sum(d['exposed_three_strict'] >= i for d in by_task.values())
                                                    for i in range(1, 6)],
        strict_clean_vs_shift=comparison('shift'), strict_clean_vs_slip=comparison('slip'),
        assigned={k: endpoints([getattr(x, k) for x in rows]) for k in ('clean', 'shift', 'slip')},
        shift=dict(applied=endpoints([x.shift for x in moved]),
                   not_applied=endpoints([x.shift for x in rows if x.xy is None]),
                   vectors=[[*xy, n] for xy, n in sorted(Counter(x.xy for x in moved).items())],
                   stable_any=sum(x.stable_shift for x in moved),
                   stable_any_and_strict=sum(x.stable_shift and x.shift['strict'] for x in moved)),
        slip=dict(triggered=len(fired), open_completed=sum(x.trigger + clock.OPEN <= x.horizon for x in fired),
                  untriggered=subset([x for x in rows if x.trigger is None]),
                  unconfirmed_after_trigger=subset([x for x in fired if not x.drop]), confirmed=subset(drops),
                  no_regrasp=subset([x for x in drops if not x.grip]),
                  regrasp_without_relift=subset([x for x in drops if x.grip and not x.lift]),
                  relift=subset([x for x in drops if x.lift]),
                  windows={str(w): clock_counts(drops, w) for w in clock.WINDOWS}))


def outcomes(rows, budget):
    """All rows here are complete to H + budget; strict always uses the original horizon."""
    if not rows:
        return None
    quick = [x for x in rows if x.at(budget)['hit']]
    return dict(hit=len(quick), hit_and_strict=sum(x.slip['strict'] for x in quick),
                hit_and_lost=sum(x.slip['lost'] for x in quick),
                strict=sum(x.slip['strict'] for x in rows), lost=sum(x.slip['lost'] for x in rows),
                relift=sum(x.lift for x in rows), regrasp=sum(x.grip for x in rows))


def shared(panels, groups, budget):
    def count(keys):
        return dict(n=len(keys), models={m: outcomes([panel[g] for g in keys], budget)
                                         for m, panel in panels.items()})
    first = next(iter(panels.values()))
    result = dict(**count(groups), groups=groups)
    if budget == clock.MAIN:
        tasks = sorted({x.task for x in first.values()})
        result['by_task'] = {t: count([g for g in groups if first[g].task == t]) for t in tasks}
        result['omit_task'] = {t: count([g for g in groups if first[g].task != t]) for t in tasks}
    return result


def report(plan, cards, panels, common_start):
    need(panels and panels.keys() == cards.keys() and all(p.keys() == plan.keys() for p in panels.values()),
         'missing participant or group')
    need(len(set(cards.values())) == len(cards) and all(re.fullmatch('[0-9a-f]{64}', c) for c in cards.values()),
         'duplicate or invalid card')
    need(common_start.keys() == plan.keys() and all(type(v) is bool for v in common_start.values()),
         'missing cross-policy handover evidence')
    common = [g for g in plan if common_start[g]]
    confirmed = [g for g in common if all(panel[g].drop for panel in panels.values())]
    moved = [g for g in common if all(panel[g].xy is not None for panel in panels.values())]
    same_shift = [g for g in moved if len({panel[g].xy for panel in panels.values()}) == 1]
    windows = {}
    for w in clock.WINDOWS:
        groups = [g for g in confirmed if all(panel[g].at(w)['full'] for panel in panels.values())]
        clean = [g for g in groups if all(panel[g].clean['strict'] for panel in panels.values())]
        windows[str(w)] = dict(all=shared(panels, groups, w), all_clean=shared(panels, clean, w))
    return dict(schema=clock.SCHEMA, official=False, new_runs=0, source_cards=cards,
                main_window=clock.MAIN, assigned=len(plan), common_start=common,
                common_drop=confirmed, common_shift=moved, same_shift=same_shift,
                models={m: individual(panel) for m, panel in panels.items()}, common_windows=windows)


def from_runs(runs):
    """The CLI calls verified() on every run before this projection."""
    plan = clock.schedule(clock.overlap.manifest())
    cards, panels = {}, {}
    hands = {g: set() for g in plan}
    ledgers = set()
    for card, rows in runs:
        clock.overlap.from_verified(card, rows)
        digest = card['provenance']['ledger_sha256']
        need(digest not in ledgers, 'same episode ledger supplied twice')
        ledgers.add(digest)
        name = card['card_sha256']
        need(name not in cards, 'duplicate self-check')
        cards[name] = name
        by_id = {r['episode_id']: r for r in rows}
        panel = panels[name] = {}
        for g, specs in plan.items():
            triple = [by_id[x['episode_id']] for x in specs]
            side = clock.project(specs, triple)
            hands[g].add(triple[0]['handover_state_sha256'])
            panel[g] = trial(specs, [observe(r) for r in triple], triple[2]['probe_events'], side)
    return report(plan, cards, panels, {g: len(v) == 1 for g, v in hands.items()})


def text(result):
    lines = [f"{len(result['models'])} participant(s), {result['assigned']} matched starts each; "
             f"{len(result['common_start'])} identical handovers across participants.",
             'H = slip trigger + 15 (end of forced opening). Strict = original terminal window, not a deadline.',
             'Participant: clean / shift / slip | moved / dropped / both exposed / also all strict | '
             'regrasp by H+60 / observed miss / censored among confirmed drops']
    for name, record in result['models'].items():
        s = record['overall']
        w = record['slip']['windows'][str(clock.MAIN)]
        lines.append(f"{name}: {s['clean']} / {s['shift']} / {s['slip']} | {s['delivered']} / {s['confirmed']} / "
                     f"{s['both_exposures']} / {s['exposed_three_strict']} | {w['hit']} / {w['observed_miss']} / {w['censored']}")
    for deadline, support in result['common_windows'].items():
        block = support['all']
        lines.append(f"Shared drops, full observation through H+{deadline}: {block['n']}; "
                     f"also clean on every participant: {support['all_clean']['n']}")
        for name, r in block['models'].items():
            if r is not None:
                lines.append(f"  {name}: by deadline {r['hit']}, also strict {r['hit_and_strict']}, "
                             f"all terminal strict {r['strict']}, ever strict then lost {r['lost']}")
    return '\n'.join(lines)
