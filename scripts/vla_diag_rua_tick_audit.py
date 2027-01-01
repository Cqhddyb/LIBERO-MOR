"""Independent, standard-library reader for the 280-tick RUA physical-clock extension."""
from collections import Counter
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vla_diag_pair_host import canonical, need, sha, valid

N, STEP, LIMIT = 280, 50_000_000, 120_000_000_000
SPAN = N * STEP
EMPTY = sha(b'')
VERSION = 'rua-physical-clock-v1'


def integer(x):
    return type(x) is int and x >= 0


def service(r, has_skill, previous, drained):
    """Validate the ordered intervals before attributing any missed acceptance points."""
    names = ('snapshot', 'frozen', 'render', 'images', 'upper', 'answer', 'skill', 'result', 'ready', 'seen')
    times = [r[name] for name in names]
    need(all(map(integer, times)) and previous <= times[0] < (r['frame'] + 1) * STEP and
         times == sorted(times) and times[-1] <= drained, 'unordered or stale request')
    need(r['snapshot'] < r['frozen'] and r['render'] < r['images'] and
         all(valid(r[k]) for k in ('packet', 'state', 'front', 'wrist', 'selected', 'applied')),
         'bad observation or command commitment')
    who = r['writer']
    need(who in ('unasked', 'expired', 'direct', 'skill') and (has_skill or who in ('unasked', 'direct')),
         'unknown or unauthorized producer')
    need(all(integer(r[k]) for k in ('upper_ns', 'skill_ns')), 'invalid IPC clock')
    if who == 'unasked':
        need(r['upper'] >= SPAN and r['upper'] == r['answer'] and r['upper_ns'] == 0,
             'upper skipped despite remaining budget')
    else:
        need(r['upper'] < SPAN and 0 < r['upper_ns'] <= r['answer'] - r['upper'], 'invalid upper window')
    if who == 'skill':
        need(r['skill'] < SPAN and 0 < r['skill_ns'] <= r['result'] - r['skill'], 'invalid skill window')
    else:
        need(r['result'] == r['skill'] and r['skill_ns'] == 0, 'unaccounted skill execution')
    if who in ('unasked', 'expired'):
        need(r['skill'] >= SPAN and r['selected'] == EMPTY, 'unexplained missing command')
    else:
        need(r['selected'] != EMPTY, 'missing proposal')


def pending(r, due):
    for start, stop in (('snapshot', 'frozen'), ('render', 'images'), ('upper', 'answer'), ('skill', 'result')):
        if r[start] <= due < r[stop]:
            return start
    return 'host'


def audit(t, h, has_skill, *, tape=None, proposals=None):
    """Physical acceptance, not sleep wakeups. Optional private bytes check every delivered prefix."""
    need(t['version'] == VERSION and integer(h) and 1 <= h <= 20 and N % h == 0 and type(has_skill) is bool,
         'wrong clock contract')
    writes, done = t['writes_ns'], t['confirmed_ns']
    need(len(writes) == len(done) == N and all(integer(a) and integer(b) and i*STEP <= a < b < (i+1)*STEP
         for i, (a, b) in enumerate(zip(writes, done), 1)), 'unqualified physical tick')
    need(integer(t['loop_ns']) and integer(t['drained_ns']) and done[-1] <= t['loop_ns'] <= t['drained_ns'] < LIMIT
         and valid(t['commands']) and valid(t['screen']), 'bad terminal clock or digest')
    if tape is not None:
        need(len(tape) == N*28 and sha(tape) == t['commands'], 'wrong private tape')
    if proposals is not None:
        need(tape is not None and len(proposals) == len(t['rows']), 'missing proposal')
    owners, grants, ages = [], [], []
    waits = Counter()
    clipped = unused = calls = 0
    for index, r in enumerate(t['rows']):
        frame = len(owners)
        need(all(integer(r[k]) for k in ('frame', 'first', 'count')) and r['frame'] == frame < N,
             'skipped or reused observation')
        service(r, has_skill, done[frame-1] if frame else 0, t['drained_ns'])
        who = r['writer']
        calls += who == 'skill'
        # Enumerate deadlines independently of the scheduler's arithmetic.
        while len(owners) < N and (len(owners)+1)*STEP < r['seen']:
            j = len(owners)
            waits[pending(r, (j+1)*STEP)] += 1
            if tape is not None:
                grip = tape[j*28-4:j*28] if j else struct.pack('<f', -1.)
                need(tape[j*28:j*28+28] == bytes(24)+grip, 'altered hold')
            owners.append('hold')
        first = len(owners)
        n = min(h, N-first)
        need(first == r['first'] and r['count'] == n and (not n or who in ('direct', 'skill')),
             'wrong physical deadline or producer')
        need((n == 0) == (r['applied'] == EMPTY) and (n < h or r['applied'] == r['selected']),
             'wrong applied block')
        if tape is not None:
            actual = tape[first*28:(first+n)*28]
            need(sha(actual) == r['applied'], 'applied digest mismatch')
        if proposals is not None:
            block = proposals[index]
            need(len(block) == (28*h if who in ('direct','skill') else 0) and
                 sha(block) == r['selected'] and block[:28*n] == actual, 'wrong proposal prefix')
        if who == 'skill' and n:
            grants.append(dict(start=first, limit=first+n, end=first+n, returned=True, reason='completed',
                               remaining=N-first-n, physical_can_act=first+n < N))
        ages.extend(w-r['snapshot'] for w in writes[first:first+n])
        owners.extend([who]*n)
        clipped += 0 < n < h
        unused += n == 0
    need(len(owners) == N and canonical(grants) == canonical(t['grants']), 'missing hand-back or tick')
    after = [owners[g['end']] if g['end'] < N else 'terminal' for g in grants]
    rows = t['rows']
    return dict(ticks=N, direct=owners.count('direct'), skill=owners.count('skill'), holds=owners.count('hold'),
                pending={k:waits[k] for k in ('snapshot','render','upper','skill','host')},
                returns=len(grants), next_tick={k:after.count(k) for k in ('direct','skill','hold','terminal')},
                acquired_images=2*len(rows), shared_images=2*calls, requests=sum(r['writer']!='unasked' for r in rows),
                clipped=clipped, unused=unused, max_action_age_ns=max(ages,default=None),
                max_write_lag_ns=max(w-i*STEP for i,w in enumerate(writes,1)),
                min_slack_ns=min((i+1)*STEP-f for i,f in enumerate(done,1)),
                max_step_ns=max(f-w for w,f in zip(writes,done)),
                render_ns=sum(r['images']-r['render'] for r in rows),
                snapshot_ns=sum(r['frozen']-r['snapshot'] for r in rows),
                upper_ns=sum(r['upper_ns'] for r in rows), skill_ns=sum(r['skill_ns'] for r in rows),
                sim_ns=SPAN, loop_ns=t['loop_ns'], drain_ns=t['drained_ns']-t['loop_ns'])
