"""Post-hoc exact packet ambiguity. No policy is trained or executed here."""
import argparse
from collections import defaultdict
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit481
import score481 as s
from camera481 import HERE, base, digest, need, read, canonical, q

CONTROL = '828ac382ce2746e689ff76035908f011e46a789c04b992d1668139b202153b21'


def ceiling(inputs, branches):
    """One binary decision per distinct visible packet, not one per row.

    `inputs` are exact visible byte strings or canonical commitments. Each ordered
    Boolean pair in `branches` indicates the success of continuing and patching.
    A shared success is compatible with either action. A shared failure cannot
    diagnose an information loss. Neither creates a conflict.
    """
    need(len(inputs)==len(branches)>0, 'need a full observation/branch join')
    groups = defaultdict(list)
    for x, outcomes in zip(inputs, branches, strict=True):
        need(type(x) is bytes and x and type(outcomes) is tuple and len(outcomes)==2
             and all(type(v) is bool for v in outcomes), 'invalid input or outcomes')
        groups[x].append(outcomes)
    impossible = sum(not (a or b) for a,b in branches)
    best = conflicts = 0
    for rows in groups.values():
        best += max(sum(side) for side in zip(*rows))
        conflicts += (True,False) in rows and (False,True) in rows
    n = len(branches)
    return dict(n=n, packets=len(groups), conflicting_packets=conflicts, no_winning_branch=impossible,
                free_choice=n-impossible, shared_choice=best, lost_to_aliasing=n-impossible-best)


def sql_check(inputs, branches):
    """Independently count conflicts by keeping the larger exclusive-action set."""
    db = sqlite3.connect(':memory:')
    try:
        db.execute('CREATE TABLE trial (packet BLOB NOT NULL, keep INT, patch INT)')
        db.executemany('INSERT INTO trial VALUES (?, ?, ?)',
                       ((p,*b) for p,b in zip(inputs,branches,strict=True)))
        row = db.execute('''WITH g AS (
             SELECT packet, COUNT(*) n, SUM(keep AND patch) either_ok,
                    SUM(NOT keep AND NOT patch) neither,
                    SUM(keep AND NOT patch) k, SUM(NOT keep AND patch) p
             FROM trial GROUP BY packet)
             SELECT SUM(n), COUNT(*), SUM(k>0 AND p>0), SUM(neither), SUM(k+p+either_ok),
                    SUM(either_ok+MAX(k,p)), SUM(MIN(k,p)) FROM g''').fetchone()
        return dict(zip(('n','packets','conflicting_packets','no_winning_branch','free_choice',
                         'shared_choice','lost_to_aliasing'),row,strict=True))
    finally:
        db.close()


def keys(job, reading, cut):
    text = job['text']
    before, now, wrist = job['images']
    # No row identity, evaluation group, label, or missing-tick count in any key.
    fields = {'text':[text], 'front':[text,before,now], 'wrist':[text,wrist],
              'all':[text,before,now,wrist], 'tool':[reading,cut]}
    return {k:canonical(x).encode('ascii') for k,x in fields.items()}


def result():
    old = audit481.audit(CONTROL)
    _, stale, points, _ = s.registered()
    fresh = s.panel.controls()[1]
    measurements = read(HERE/'readings.json')
    profiles = {}
    for arm, jobs in [('fresh',fresh),('old',stale)]:
        profiles[arm] = {}
        for positive, word in base.POLARITY.items():
            selected = sorted((j for j in jobs if j['positive'] is positive),key=lambda j:j['pair'])
            need([j['pair'] for j in selected]==list(range(32)), 'incomplete set')
            packets = []
            for job,p in zip(selected,points,strict=True):
                measure = measurements[digest(job['images'][:2])]['value']
                threshold = old['tool']['fits'][str(p['start'])]['cut']
                packets.append(keys(job,measure,threshold))
            scores = {}
            for name in base.OUTCOMES:
                branches = [tuple(b[name] for b in p['branches']) for p in points]
                scores[name] = table = {}
                for profile in packets[0]:
                    visible = [r[profile] for r in packets]
                    table[profile] = ceiling(visible,branches)
                    need(table[profile]==sql_check(visible,branches),'independent recount failed')
                for subset in ('front','wrist'):
                    need(table['text']['shared_choice'] <= table[subset]['shared_choice']
                         <= table['all']['shared_choice'],'more cues reduced packet upper bound')
                # Do not compare this three-image actor with a front-only limit.
                need(old['model'][word][arm][name]['hits'] <= table['all']['shared_choice'] and
                     old['tool'][arm][name]['hits'] <= table['tool']['shared_choice'], 'actor/input mismatch')
            profiles[arm][word] = scores
    return dict(control=CONTROL, panel='camera-age', method='post-hoc-visible-packets-v1',
                score=None, new_calls=0, profiles=profiles)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expect',required=True)
    args = parser.parse_args()
    report = result()
    need(digest(report)==args.expect and canonical(read(HERE/'bounds.json'))==canonical(report), 'wrong report')
    print('Empirical upper bounds, not scores. Strict: distinct packets / conflicts / maximum hits of 32')
    for arm, words in report['profiles'].items():
        for word,kinds in words.items():
            print(arm,word,', '.join(f"{k} {r['packets']}/{r['conflicting_packets']}/{r['shared_choice']}"
                                    for k,r in kinds['strict'].items()))
