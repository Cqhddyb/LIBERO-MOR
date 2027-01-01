"""Separate choosing a failing action from having no successful action available.

Caller supplies *matched, independently verified* physical outcomes for each branch and
an actual executed choice, not a prediction, ranking or replay-as-policy. No simulator.
"""
from collections import Counter


def decision(options, audit_only, selected, actual):
    """Score one branch point. Do not silently recode an untested option as a failure."""
    if (type(options) is not dict or len(options)<2 or type(audit_only) is not dict or not audit_only
            or set(options)&set(audit_only) or type(selected) is not str or selected not in options
            or any(type(k) is not str or not k or type(v) is not bool
                   for k,v in (*options.items(), *audit_only.items())) or type(actual) is not bool):
        raise ValueError('complete, disjoint, typed physical outcomes required')
    if actual!=options[selected]:
        raise ValueError('live outcome differs from the corresponding measured branch')
    reachable = any(options.values())
    discriminating = reachable and not all(options.values())
    cause = ('achieved' if actual else 'choice_miss' if reachable else
             'outside_menu' if any(audit_only.values()) else 'unresolved')
    return dict(result=cause, reached=actual, in_menu_possible=reachable,
                tested_possible=reachable or any(audit_only.values()),
                discriminating=discriminating, selected=selected)


def card(rows, expected, default):
    """Report numerator/denominator, preserving zeros and absent opportunities separately.

    expected must be an ordered list of request IDs independently supplied by the host.
    The caller must verify initial states, prefix, clocks, actor, and actual control delivery.
    """
    fields = {'request', 'options', 'audit_only', 'selected', 'actual'}
    if (type(default) is not str or not default or type(expected) is not list or not expected
            or any(type(k) is not str or not k for k in expected)
            or len(set(expected))!=len(expected) or type(rows) is not list
            or any(type(r) is not dict or set(r) != fields for r in rows)
            or [r['request'] for r in rows]!=expected):
        raise ValueError('missing, duplicate or reordered request')
    totals = Counter({k:0 for k in ('achieved','choice_miss','outside_menu','unresolved')})
    details, possible, extra, useful, rescue, harm = [],0,0,[],[],[]
    for row in rows:
        opts, other = row['options'], row['audit_only']
        d = decision(opts,other,row['selected'],row['actual'])
        if default not in opts or set(opts)!=set(rows[0]['options']) or set(other)!=set(rows[0]['audit_only']):
            raise ValueError('inconsistent action sets or default')
        details.append(dict(d,request=row['request']))
        totals[d['result']]+=1
        possible+=d['in_menu_possible']
        extra+=d['tested_possible']
        if d['discriminating']:
            useful.append(d['reached'])
            if not opts[default]:
                rescue.append(d['reached'])
            else:
                harm.append(not d['reached'])
    def fraction(xs):
        return dict(numerator=sum(xs),denominator=len(xs),rate=sum(xs)/len(xs) if xs else None)
    return dict(requests=len(expected), outcomes=dict(totals), live_success=totals['achieved'],
                possible_in_menu=possible, possible_in_tested_set=extra,
                informative=fraction(useful), rescue=fraction(rescue), harm=fraction(harm), rows=details)


def score(manifest, rows):
    """Check a predeclared action universe as well as the independent request roster."""
    if type(manifest) is not dict or set(manifest) != {'expected', 'default', 'options', 'audit_only'}:
        raise ValueError('expected a request roster, default, allowed actions and restricted audit actions')
    for key in ('options', 'audit_only'):
        keys = manifest[key]
        if (type(keys) is not list or not keys or any(type(k) is not str or not k for k in keys)
                or len(set(keys)) != len(keys)):
            raise ValueError('invalid action manifest')
    result = card(rows, manifest['expected'], manifest['default'])
    if any(set(manifest[k]) != set(rows[0][k]) for k in ('options', 'audit_only')):
        raise ValueError('measured branches do not cover exactly the registered action set')
    return result


def parse(raw):
    """Reject duplicate JSON keys before they could overwrite a measured branch."""
    import json
    def unique(items):
        value = dict(items)
        if len(value) != len(items):
            raise ValueError('duplicate field or branch')
        return value
    return json.loads(raw, object_pairs_hook=unique)


if __name__ == '__main__':
    import argparse
    import json
    from pathlib import Path
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('manifest', type=Path, help='Independent roster and action sets (JSON)')
    cli.add_argument('rows', type=Path, help='Ordered, verified branch outcomes (JSON array)')
    args = cli.parse_args()
    try:
        report = score(parse(args.manifest.read_bytes()), parse(args.rows.read_bytes()))
    except (OSError, ValueError) as exc:
        cli.error(str(exc))
    print(json.dumps(report, sort_keys=True, allow_nan=False))
