"""Cross-check both planner-side logs against the public presentation and independent scorer."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path

import exam164 as x
from exam164 import encode, need, p, sha, skill, tree
import vla_diag_rua_intent_format as cli

PILOT = '67f58e19aba21b8af5b220d378c4e94353283fc93e3ba71a2a2fec6bcfad27de'
REST = 'e2117f429a15864411677de03830d67075adc8daa03713e7d1cfcadab41fcbfe'


def load():
    pilot=skill.read(p.HERE/'pilot.json')
    raw=gzip.decompress((p.HERE/'rest.json.gz').read_bytes())
    rest=json.loads(raw,object_pairs_hook=tree.strict_object)
    need(encode(rest)+b'\n'==raw and x.pilots(pilot)==PILOT and sha(encode(rest))==REST,'wrong endpoint receipts')
    return pilot,rest


def breakdown(rows,split='transfer'):
    """Count pre-parse tokens separately; never reinterpret a wrong-format answer."""
    spec=p.frozen()[0]
    need(split in ('dev','transfer'),'unknown split')
    words={m:Counter() for m in p.MODES}
    correct=Counter()
    for r in rows:
        a=spec['inputs'][r['question']]
        g=a['group']
        if (g<4)!=(split=='dev'):
            continue
        m,first,intent=a['mode'],a['first'],a['intent']
        words[m][r['word']]+=1
        action=p.choice(first,m,r['answer'])
        if action is not None and spec['rows'][g]['table'][action][intent]:
            correct[m,intent,first]+=1
    return words,correct


def check(archive=None):
    pilot,rest=load()
    report=x.build(pilot,rest)
    need(encode(report)==encode(skill.read(p.HERE/'card.json')),'changed totals')
    images=tree.read_images(x.e.bank(),archive) if archive else None
    for model in x.MODELS:
        x.verify(model,'pilot',pilot[model],images)
        x.verify(model,'rest',rest[model],images)
        rows=pilot[model]['rows']+rest[model]['rows']
        separate=cli.score(cli.transcript(rows))
        need(all(report['results'][model][k]==v for k,v in separate.items()),'external score drift')
    return report


def display(report):
    pilot,rest=load()
    for model,reporting in report['results'].items():
        print('164 |',model,end=' | ')
        cli.display(reporting)
        words,c=breakdown(pilot[model]['rows']+rest[model]['rows'])
        print('name requested | observed vocabulary',dict(sorted(words['name'].items())))
        for intent in p.INTENTS:
            print('button |',intent,'correct when direct first or second (each /16):',
                  c['button',intent,'direct'],c['button',intent,'delegate'])


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--archive',type=Path)
    display(check(ap.parse_args().archive))
