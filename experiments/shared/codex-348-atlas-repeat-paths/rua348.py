"""Project complete 338/339/341 contact records; do not treat sensor holds as new tasks."""
import argparse
from collections import Counter
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
PIPES = SHARED/'codex-341-rua-physical-pipes'
sys.path[:0] = [str(PIPES),str(HERE.parents[2]/'scripts')]
import read341 as pipes
import read_hold339 as hold
import vla_diag_rua_contact_timing as timing
from vla_diag_atlas_outcomes import encode, pin, read, require

visual, text = hold.clean, hold.old
PINS = {
    '338':'d2c3504ac09a697e61f9ede824daca19fae019e08ba829b8dbe1b5c361340433',
    '339':'98892e435af22cd768385181aff6adc8c77e6dc7b328718af55655a617c6f5de',
    'hold':'fdeebcb195da518d74f63ec5dbb5762240ff54b72878297eac38f93eb17e0ca6',
    '341':'bd39c8d3c6d8bd66b5b0d28e3e9375cee70f3a44d0542c3018a889918f02f408',
}
MAIN = ('fixed__takeover','hybrid__takeover')


def task(label, tag):
    if label=='338':
        r = text.screen()['requests'][tag]
        return r['scene_id'], r['init'], r['goal'], r['request_id'], r['bddl_sha256']
    r = visual.schedule()[tag]
    return r['scene'], r['layout'], r['goal'], r['request'], r['bddl']


@lru_cache(maxsize=1)
def sources():
    panels, keys = {}, set()
    for name, reader in [('338',text),('339',visual),('hold',hold),('341',pipes)]:
        folder = PIPES if name=='341' else reader.HERE
        payload = folder/('hold.json.gz' if name=='hold' else 'physical.json.gz')
        card = folder/('hold-card.json' if name=='hold' else 'card.json')
        doc = text.load(payload)
        source = reader.verify(doc,PINS[name])
        require(encode(source)==encode(read(card)), 'original card changed')
        for job, entry in zip(reader.tickets(),doc['trials'],strict=True):
            if name=='hold':
                label, row = name+str(job['count']), entry['trial']
            else:
                label, row = name, entry
            tag = job['id'][:3 if name=='341' else 2]
            scene, i, goal, request, bddl = task(label,tag)
            plan = dict(schema=timing.VERSION,scene=scene,layout=i,goal=goal,request=request,bddl=bddl,
                        start=row['start'],registration=job['registration'])
            spec, batch = panels.setdefault(label,{}).setdefault(tag,(plan,[]))
            require(encode(plan)==encode(spec) and job['key'] not in keys and job['key']==row['wire']['key'],
                    'mixed request, missing row or repeated trial')
            keys.add(job['key'])
            batch.append({k:row[k] for k in ('wire','events','online','replay','start')})
    require(len(keys)==72 and {k:len(v) for k,v in panels.items()}=={'338':4,'339':4,'hold1':4,'hold2':4,'341':2}
            and all(len(rows)==4 for part in panels.values() for plan,rows in part.values()), 'incomplete panel')
    return panels


def summarize(results):
    by_pair = {}
    for key in MAIN:
        cases = [r['contrasts'][key] for r in results.values()]
        cuts = [x['split'] for x in cases if x['split'] is not None]
        by_pair[key] = dict(n=len(cases),writer_changes=sum(x['writer'] is not None for x in cases),
                            command_changes=len(cuts), prior=dict(Counter(x['before']['mode'] for x in cuts)),
                            already_over_two=sum(x['already_over_two'] for x in cuts),
                            strict=dict(Counter(x['strict'] for x in cases)))
    return by_pair


def rebuild():
    panels = {}
    for label, group in sources().items():
        results = {tag:timing.score(plan,pin(plan),batch,pin(batch)) for tag,(plan,batch) in group.items()}
        panels[label] = dict(quartets=results,summary=summarize(results))
    return dict(schema='open-control-contact-348c-v1',sources=PINS,conditions=panels,participant_score=None)


def show(card):
    for label, section in card['conditions'].items():
        print(label, section['summary'])
        for tag, row in section['quartets'].items():
            for pair in MAIN:
                r = row['contrasts'][pair]
                if r['split']:
                    print(label,tag,pair,r['strict'],r['writer'],r['command'],r['split'])
            for arm, r in row['arms'].items():
                if r['spans']['bystander']['ticks']:
                    print(label,tag,arm,'bystander',r['spans']['bystander'],r['bystander_third'],r['third_writer'],
                          r['bystander_finger_run3'])
    print('contact timing',pin(card))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write',action='store_true')
    ap.add_argument('--example',type=Path,help='new folder for one complete quartet and both commitments')
    args = ap.parse_args()
    card = rebuild()
    dest = HERE/'rua-contact.json'
    if args.write:
        with dest.open('xb') as out:
            out.write(encode(card)+b'\n')
    require(encode(card)==encode(read(dest)), 'different timing card')
    if args.example:
        plan, trials = sources()['hold2']['2r']
        case = card['conditions']['hold2']['quartets']['2r']
        args.example.mkdir(exist_ok=False)
        for name, doc in [('plan',plan),('trials',trials),('expected',case)]:
            (args.example/(name+'.json')).write_bytes(encode(doc)+b'\n')
        print('example --plan-pin',case['plan'],'--receipts-pin',case['receipts'])
    show(card)
