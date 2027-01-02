"""Check the displayed table against the existing paired report. No new scoring or simulation."""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
B3 = SHARED/'codex-024-b3/ten_policy'
COPY = SHARED/'codex-079-multimodel-ten-policy-canonical-release/release'
B8 = SHARED/'stage8b-prefix-complete'
ORDER = ('openvla_oft','pi05','univla','groot_n1','cogact','pi0_fast','smolvla','intact_zero',
         'tbdvla','molmoact2_libero')


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def read(path, pin=None):
    data = path.read_bytes().replace(b'\r\n',b'\n')
    require(pin is None or sha256(data).hexdigest() == pin, 'source changed: '+path.name)
    return data


def receipt_counts():
    clean = json.loads(read(B8/'clean_only.json','1ba3a1a0cf1b0829ce321968562a7dcee8e92b820ac5954cce6d7fd8b545b442'))
    part = json.loads(read(B8/'partial_replay.json','9b11e4f99c6d7ddfef864bc6b286a2ac452b0bed86bc88734569df1e97cb2e9c'))
    gate = json.loads(read(B8/'sensitivity.json','83ed1dbddee606a63b9178927be759a6093ce74f6871030e2c94fe5da4a937c1'))
    probes = [p for r in part['arms'].values() for p in r['probes'].values()]
    require([sum(p[k] for p in probes) for k in ('observed','withheld','frozen')] == [896,128,1024] and
            len(clean['summary']) == 4 and all(d['n'] == 185 and d['clean_shortfall'] > 0
                                              for d in clean['summary'].values()) and
            gate['formal_complete'] is False and gate['formal_gate'] is None, 'Stage 8B scope changed')


def table():
    # Use the original reader: includes card hashes, Core and Pace schedules, native and tool-agent ledgers.
    sys.path.insert(0,str(SHARED/'codex-342-pace-displacement'))
    import recount342 as src
    r = src.report()
    require(src.pin(r) == '31bf4a6f7149b85f2d6118a1a21ef0b4093e054e20108ab619d4aacf96dbc7e4' and
            r == src.load(src.HERE/'cards.json') and set(r['native']) == set(ORDER), 'cohort changed')
    for name in ('ledger.json','audit.json','table1_multidim_capabilities.md','table2_stage7_pace_closed_loop.md'):
        require(read(B3/name) == read(COPY/name), 'different ten-policy archive: '+name)
    rows = ['| Native policy | Clean /100 | Tasks with any success /20 | Tasks passing all five /20 | Lockstep /39 | Pace /39 | Lost / gained |',
            '|---|---:|---:|---:|---:|---:|---:|']
    nc = replay = added_pace = 0
    for mid in ORDER:
        item = r['native'][mid]
        c, t = item['core'], item['cadence']['tracks'][src.LIVE]['all_39']
        ignored = sum(p['nc'] for p in c['probes'].values())
        card = json.loads(read(COPY/f'diagnostic_card_{mid}.json'))['provenance']
        require(card['cpu_subprocess_replays_passed'] == card['cpu_subprocess_replays_total'] == 560-ignored,
                'Core replay coverage changed')
        replay += card['cpu_subprocess_replays_passed']
        nc += ignored
        if mid in ('tbdvla','molmoact2_libero'):
            added_pace += card['pace_cpu_terminal_state_exact']
        require(t['n'] == 39 and t['before']-t['lost']+t['gained'] == t['after'], 'not the paired panel')
        values = [item['name'],c['strict'],c['any_task_count'],c['all_five_task_count'],t['before'],t['after'],
                  f"{t['lost']} / {t['gained']}"]
        rows.append('| '+' | '.join(map(str,values))+' |')
    require((replay,nc,added_pace) == (5255,345,312), 'replay or applicability mismatch')
    pose = r['pose_agent']['tracks'][src.LIVE]['all_39']
    require((pose['before'],pose['after'],pose['n']) == (0,0,39), 'pose track changed')
    return '\n'.join(rows)


if __name__ == '__main__':
    text = table()
    receipt_counts()
    if sys.argv[1:] == ['--table']:
        print(text)
    else:
        require(not sys.argv[1:], 'unknown options')
        page = (HERE/'README.md').read_text(encoding='utf8')
        require(page.count(text) == 1,'display table differs from verified paired results')
        for link in re.findall(r'\]\(([^)]+)\)', page):
            require((HERE/link).exists(), 'missing target: '+link)
        print('OK: ten-policy table, replay scope, separate pose results, Stage 8B counts and links.')
