"""Use the same sealed pair as 330. No access to transfer answers or unfinished runs."""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PARENT = HERE.parent/'codex-330-rua-tabletop-paired-peers'
sys.path[:0] = [str(HERE.parents[2]/'scripts'),str(PARENT)]
import pairs330 as paired
from pairs330 import big,small,need,pin
import vla_diag_rua_final_command as reader

PAIR = '0f2a0eb8624eed6b6f83458451898eae320ae9d80984cc13e0b0066f92de9b7b'
SS = '4dde074112bfaf81de16243ad5ea1eb9822643d14c65ff147bf4faf93dba308c'
LS = '1b2d1b4ab0aaacadc62e738cb1427cf942c22bc1390d601935a10f2f9c08a19a'
SA = 'e4ea4ed9efd614eec7e942d63bb4b3989e9e928e3986da1b4deaff98eec79d77'
LA = '3ab69ba37bfde0ed1aaacbd860dd42b1e00757f9c794c8981a2e425306c7bf0a'


def align(left,right):
    for a,b in zip(left['rows'],right['rows'],strict=True):
        need(a['index']==b['index'] and a['position']==b['position'], 'positions do not match')
        if a['arm']==b['arm']:
            need(a['outcomes']==b['outcomes'], 'same selected arm gives two verdicts')
    results = {}
    for metric in reader.METRICS:
        levels = {}
        for mode in reader.MODES:
            a,b = (v['metrics'][metric][mode] for v in (left,right))
            need(a['required']==b['required'], 'different switch opportunities')
            changes = reader.transition((l['outcomes'][mode][metric],r['outcomes'][mode][metric])
                                         for l,r in zip(left['rows'],right['rows'],strict=True))
            switch = reader.transition((k in a['passed'],k in b['passed']) for k in a['required'])
            need(changes['before']==a['positions']['after'] and changes['after']==b['positions']['after'],
                 'different marginal')
            levels[mode] = dict(positions=changes,switches=switch,
                gap_shift=changes['net']-(levels['f32']['positions']['net'] if mode!='f32' else changes['net']))
        results[metric] = levels
    return results


def build():
    source,target = big.read(small.HERE/'pilot'),big.read(PARENT/'pilot')
    original = paired.compare(source,target,SS,LS,SA,LA)
    need(pin(original)==PAIR and original==json.loads((PARENT/'paired.json').read_bytes()), 'changed 330 pair')
    participants = {}
    for key,(doc,_,receipt) in zip(('2B','8B'),(source,target),strict=True):
        participants[key] = reader.score(doc,receipt['plan'],receipt['ledger'])
    results = align(participants['2B'],participants['8B'])
    for m,levels in results.items():
        for key,expected in [('positions',original['position_pairs'][m]),
                             ('switches',original['same_instruction_required'][m]['both_correct_and_completed'])]:
            v = levels['f32'][key]
            need({k:v[k] for k in ('n','both','gain','loss','neither')}==
                 {k:expected[k] for k in ('n','both','gain','loss','neither')} and
                 (v['before'],v['after'])==(expected['small'],expected['large']), 'different original pairing')
    return dict(original=PAIR,transport=reader.checked.HOST,direction=['2B','8B'],participants=participants,
                comparison=results,online_reruns=0)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--publish',action='store_true')
    args = ap.parse_args()
    result = build()
    raw = (json.dumps(result,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode()
    path = HERE/'card.json'
    if args.publish:
        with path.open('xb') as out:
            out.write(raw)
    need(path.read_bytes().replace(b'\r\n',b'\n')==raw,'different published report')
    print(pin(result))
    for name,entry in result['participants'].items():
        print(name,entry['final_grants'],'issued;',entry['selected_paths'],'paths;',entry['no_final_grant'],'stops')
        for m,levels in entry['metrics'].items():
            print(m,[(k,v['positions']['after'],v['positions']['gain'],v['positions']['loss'],
                  v['switches']['changed_pass'],v['switches']['changed']) for k,v in levels.items()])
    for mode,v in result['comparison']['strict'].items():
        print(mode,v['positions'])
