"""Check both single-label sessions, historical inputs, and paired changes per question."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path

import exam166 as x
from exam166 import card164, encode, need, panel, sha, single, skill, tree
import vla_diag_rua_intent_format as cli

PILOT='a70d29f25cb76559c8c9c36de6c5c83144edac7b0395ccd26bbbab13b4febcbc'
REST='5612bbffc06da019b6a9cbf31e2db1080152413da807c31ba1179513d78e0717'


def load():
    pilot=skill.read(panel.HERE/'pilot.json')
    raw=gzip.decompress((panel.HERE/'rest.json.gz').read_bytes())
    rest=json.loads(raw,object_pairs_hook=tree.strict_object)
    need(encode(rest)+b'\n'==raw and x.pilots(pilot)==PILOT and sha(encode(rest))==REST,'unknown receipts')
    return pilot,rest


def submissions(model):
    need(model in x.MODELS,'unknown archive')
    def collect(records,menu):
        a,b=records
        return cli.transcript(a[model]['rows']+b[model]['rows'],menu)
    return collect(card164.load(),x.old.mixed),collect(load(),single)


def check(archive=None):
    a,b=load()
    result=x.build(a,b)
    need(encode(result)==encode(skill.read(panel.HERE/'card.json')),'score drift')
    images=tree.read_images(x.old.e.bank(),archive) if archive else None
    previous=card164.check(archive)
    for m,data in result['results'].items():
        single.verify(m,'pilot',a[m],images)
        single.verify(m,'rest',b[m],images)
        report=cli.compare(*submissions(m))
        need(data['mixed_to_single']==report['mixed_to_single'],'paired answer drift')
        for name,r in (('mixed',previous['results'][m]),('single',data)):
            need(all(r[k]==v for k,v in report[name].items()),'external score mismatch')
    return result


def display(doc):
    a,b=load()
    inputs=panel.frozen()[0]['inputs']
    for m,data in doc['results'].items():
        print('166 |',m,'input tokens mixed to single',data['previous_input_tokens'],data['input_tokens'])
        cli.display(data)
        for mode,pairs in data['mixed_to_single']['transfer'].items():
            words=Counter(r['word'] for r in a[m]['rows']+b[m]['rows']
                          if inputs[r['question']]['group']>=4 and inputs[r['question']]['mode']==mode)
            print(mode,'words',dict(words),'mixed to single',pairs['all'])


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--archive',type=Path)
    display(check(ap.parse_args().archive))
