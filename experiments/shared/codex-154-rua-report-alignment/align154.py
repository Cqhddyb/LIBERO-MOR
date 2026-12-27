"""Post-hoc alignment: routed declarations versus end-only answers. No logits, frames or actions exported."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/name) for name in ('codex-153-rua-terminal-cross','codex-150-rua-live-budget')]
import card153 as observer
from freeze153 import e,encode,need,sha,skill,tree
import card150 as clock
import card137 as routed
import card131 as online
from vla_diag_rua_completion import completion

VERSION = 'rua-terminal-alignment-v1'


def read_gz(path):
    data = gzip.decompress(path.read_bytes())
    doc = json.loads(data,object_pairs_hook=tree.strict_object)
    need(data==encode(doc)+b'\n','changed source serialization')
    return doc


def same_profile(gate):
    online.host.verify_gate(gate)
    target = observer.x.large.profile()
    need(gate['pin']==target['model'] and all(gate[k]==target[k] for k in
         ('torch','transformers','threads','device','dtype','decoder','limits','warmups')),'different worker')


def reference(model,rest):
    pilot = skill.read(observer.HERE/f'pilot-{model}.json',observer.PILOT[model])
    full = rest[model]
    need(observer.x.verify(model,'pilot',pilot)==observer.x.verify(model,'rest',full),'different probes')
    return {c['question']:c['answer'] for c in pilot['calls']+full['calls']}


def attach(case,words,rgb,fingerprint,strict,previous,choices):
    """The requested goal is not reconstructed from the package or destination the worker chose."""
    bank = e.bank()
    need(len(words)==4 and all(w in e.model.WORDS[i] for i,w in enumerate(words[:3])) and
         words[3] in observer.terminal.OPTIONS,'no completed motion')
    actual = tree.route(words[:2])
    leaf = bank.ends[tree.node(case,words[:3])]
    expected = tree.evidence.physical(leaf,case.goal)
    key,text,frames = bank.question(case,words[:3])
    need(previous==key and frames==rgb==leaf['views'][-1]['rgb'] and
         fingerprint==[expected[k] for k in ('requested','commands','states')] and
         type(strict) is bool and expected['process']['terminal']['strict'] is strict,
         'different prompt, camera, motion, state or physical truth')
    spec = observer.terminal.roster()
    entry, = [r for r in spec['rows'] if r['leaf']==leaf['physical']['key']]
    question = entry['questions'][case.goal]
    need(entry['route']==actual and entry['layout']==case.init and entry['blocked'] is case.fault and
         entry['suffix']==words[2] and entry['truth'][case.goal] is strict and
         question==tree.question_id(observer.f.prompt(case.goal),frames) and question!=key and
         choices[question] in observer.terminal.OPTIONS,'wrong independent question')
    return dict(condition=case.key,layout=case.init,goal=case.goal,actual=actual,suffix=words[2],
                leaf=entry['leaf'],motion=sha(encode(fingerprint)),rgb=tree.pixel_id(rgb),strict=strict,
                original_question=key,terminal_question=question,before=words[3],after=choices[question],status='paired')


def sequential(model,reference,images):
    bank = e.bank()
    if model=='8b':
        log = read_gz(online.HERE/'episodes.json.gz')
        report,items = online.checked_data()
        for gate in log['gates'].values():
            same_profile(gate)
        rows = []
        for case,item in zip(e.room.PLAN,items,strict=True):
            r = item['row']
            need(case.key==r['key'] and r['goal']==case.goal,'swapped agent trajectory')
            words = online.live.words(r)
            view = r['online']['decisions'][-1]
            q = item['queries'][-1]
            if images is not None:
                import numpy as np
                rgb = np.frombuffer(images[tree.pixel_id(view['rgb'])],np.uint8).reshape(2,256,256,3)
                raw = online.wire.pack(case.meta(words[:3],view['opening']),rgb)
                need(sha(raw)==q['reply']['query'],'agent packet changed')
            key = sha(bytes.fromhex(q['prompt']+''.join(view['rgb'])))
            ph = r['physical']
            rows.append(attach(case,words,view['rgb'],[ph[k] for k in ('requested','commands','states')],
                               ph['process']['terminal']['strict'],key,reference))
    else:
        need(model=='2b','unknown selector')
        report = routed.checked()
        answers = {}
        for split,part in skill.read(e.HERE/'receipts.json').items():
            subset = e.verify(split,part,images)
            need(not set(subset).intersection(answers),'repeated question')
            answers.update(subset)
        played,used = bank.play(lambda k,text,rgb:answers[k])
        need(used==answers,'unreachable answer')
        rows = []
        for entry in played:
            case,words,ph = entry['case'],entry['history'],entry['physical']
            need(ph is not None,'missing terminal state')
            _,_,rgb = bank.question(case,words[:3])
            rows.append(attach(case,words,rgb,[ph[k] for k in ('requested','commands','states')],
                               ph['process']['terminal']['strict'],entry['refs'][3],reference))
    need(len(rows)==40 and [row['condition'] for row in rows]==[c.key for c in e.room.PLAN],'incomplete panel')
    return report['ledger'],rows


def timed(reference,archive):
    report = clock.check(archive)
    rows = {'repeat':[], 'cache':[]}
    for doc in (skill.read(clock.HERE/'pilot.json'),read_gz(clock.HERE/'transfer.json.gz')):
        same_profile(doc['gate'])
        for item in doc['rows']:
            r = clock.detail(item)
            meta,case = clock.exam.label(r['slot'])
            p = item['physics']['primary']
            strict = r['cost']['strict']
            if r['accepted']:
                words = clock.bank.reference()[0][meta['branch']]['tools']+[r['decision'],r['claims']]
                q = item['queries'][-1]
                rgb = p['calls'][-1]['rgb']
                key = sha(bytes.fromhex(q['prompt']+''.join(rgb)))
                row = attach(case,words,rgb,[p['prefix'][k] for k in ('requested','commands','states')],
                             strict,key,reference)
            else:
                need(r['claims'] is None,'inadmissible declaration')
                row = dict(condition=case.key,layout=case.init,status=r['end'],strict=strict)
            rows[r['mode']].append(dict(slot=r['slot'],**row))
    need(sorted(x['slot'] for part in rows.values() for x in part)==list(range(20)),'missing clock slot')
    return [report[k]['ledger'] for k in ('development','transfer')],rows


def summarize(rows):
    active = [r for r in rows if r['status']=='paired']
    need(len({r['condition'] for r in rows})==len(rows),'repeated source condition')
    def strata(y):
        target = 'DONE' if y else 'FAILED'
        table = [r for r in active if r['strict'] is y]
        flags = Counter((r['before']==target,r['after']==target) for r in table)
        return dict(n=len(table),both_right=flags[True,True],both_wrong=flags[False,False],
                    corrected=flags[False,True],new_errors=flags[True,False],
                    answers=dict(Counter(r['before']+'->'+r['after'] for r in table)))
    return dict(registered=len(rows),status=dict(Counter(r['status'] for r in rows)),
                physical_unknown=sum(r['strict'] is None for r in rows),
                known_unpaired_positive=sum(r['status']!='paired' and r['strict'] is True for r in rows),
                question_pairs=len(active),distinct_images=len({r['rgb'] for r in active}),
                distinct_before=len({r['original_question'] for r in active}),
                distinct_after=len({r['terminal_question'] for r in active}),
                wrong_route=sum(r['actual']!=r['goal'] for r in active),
                before=completion((r['strict'],r['before']) for r in active),
                after=completion((r['strict'],r['after']) for r in active),positive=strata(True),negative=strata(False))


def build(archive=None):
    seen = observer.check(archive)
    rest = read_gz(observer.HERE/'remaining.json.gz')
    images = None if archive is None else tree.read_images(e.bank(),archive)
    ledgers,panels,answers = {},{},{}
    for model in observer.f.MODELS:
        answers[model] = reference(model,rest)
        ledgers[model],panels[model] = sequential(model,answers[model],images)
    ledgers['timed'],clocks = timed(answers['8b'],archive)
    ledgers['terminal'] = sha(encode(seen)+b'\n')
    panels.update(clocks)
    parts = {}
    for split,dev in (('dev',True),('transfer',False)):
        sub = {k:[r for r in rows if (r['layout']==0)==dev] for k,rows in panels.items()}
        ids = {name:{r['terminal_question'] for r in sub[name] if r['status']=='paired'} for name in panels}
        parts[split] = dict(summary={name:summarize(rows) for name,rows in sub.items()},rows=sub,
                shared_8b_lookups={a+'_'+b:len(ids[a]&ids[b]) for a,b in
                                  [('8b','repeat'),('8b','cache'),('repeat','cache')]},
                unique_8b_lookups=len(ids['8b']|ids['repeat']|ids['cache']))
    return dict(schema=VERSION,ledgers=ledgers,**parts,new_rollouts=0,new_inferences=0,causal=False)


def check(archive=None):
    doc = build(archive)
    need(encode(doc)+b'\n'==skill.raw(HERE/'aligned.json'),'alignment changed')
    return doc


def display(doc):
    for name,r in doc['transfer']['summary'].items():
        print('154 |',name,'| paired reports',r['question_pairs'],'/',r['registered'],
              '| correct before / end only',r['before']['correct_declaration']['n'],
              r['after']['correct_declaration']['n'],'| unique end-only',r['distinct_after'])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--archive',type=Path)
    ap.add_argument('--publish',action='store_true')
    args = ap.parse_args()
    if args.publish:
        tree.save(HERE/'aligned.json',build(args.archive))
    doc = check(args.archive)
    print(sha(encode(doc)+b'\n'))
    display(doc)
