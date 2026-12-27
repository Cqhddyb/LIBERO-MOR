"""Bind both subcards to archived choices. Echo verification is not a fresh agent run."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_joint as joint
from vla_diag_rua_joint import encode, fixed, need, sha, tree, x


def merge(routed,supplied):
    need(all(routed[k]==supplied[k] for k in routed.keys() & supplied.keys()),'two replies to one visible question')
    return {**routed,**supplied}


def source(model):
    original = x.f.card137.checked()
    if model=='2b':
        seq = tree.skill.read(x.e.HERE/'answers.json')
        routed = {a['question']:a['answer'] for a in seq['answers']}
        expected = original['selected']
    else:
        need(model=='8b','unsupported archive')
        routed = {}
        for r in tree.parents()[1]:
            for obs,q in zip(r['row']['online']['decisions'],r['queries'],strict=True):
                k = sha(bytes.fromhex(q['prompt']+''.join(obs['rgb'])))
                v = q['reply']['choice']
                need(routed.setdefault(k,v)==v,'inconsistent original answer')
        seq = x.e.bank().transcript(routed)
        expected = original['archived']
    need(x.e.bank().score(seq)==expected,'archived path changed')
    sub,answers = fixed.join(model,tree.skill.read(fixed.HERE/'responses.json')[model])
    need(sub==fixed.check()['models'][model],'archived supplied panel drift')
    both = merge(routed,answers)
    need(joint.score(dict(roster=joint.ROSTER,schema=joint.VERSION,answers=both))['routed']==expected,'union mismatch')
    return both,expected,sub['report']


def summary(model):
    answers,seq,feedback = source(model)
    seen = []
    def lookup(k,text,rgb):
        need(k not in seen,'repeated evidence')
        seen.append(k)
        return answers[k]
    doc,card,_,_ = joint.panel(lookup)
    need(doc['answers']==answers and encode(seq)==encode(card['routed']) and encode(feedback)==encode(card['supplied']),
         'changed source judgments')
    return card,dict(schema=joint.VERSION,roster=joint.ROSTER,archive=model,fixture_only=True,
        worker_source=sha(tree.skill.raw(HERE/'echo141.py')),ordered_questions=sha(encode(seen)),
        submission=card['submission'],routed_card=sha(encode(seq)),supplied_card=sha(encode(feedback)),
        accounting=card['accounting'])


def check(model):
    card,proof = summary(model)
    need(encode(proof)+b'\n'==tree.skill.raw(HERE/(model+'.json')),'round-trip reference mismatch')
    return card


def example():
    import example141
    doc,card,_,_ = joint.panel(lambda k,t,r:example141.decide(t,b'',b''))
    evidence = dict(worker=sha(tree.skill.raw(HERE/'example141.py')),submission=sha(encode(doc)),
                    card=sha(encode(card)),accounting=card['accounting'])
    need(encode(evidence)+b'\n'==tree.skill.raw(HERE/'demo.json'),'changed example decisions')
    return card


def audited():
    return {'2b':check('2b'),'8b':check('8b'),'example':example()}


def test_transport(model,archive,out):
    answers,_,_ = source(model)
    out.mkdir(parents=True)
    tree.save(out/'fixture.json',answers)
    argv = [sys.executable,'-I','-u',str(HERE/'echo141.py'),str(out/'fixture.json')]
    actual = joint.run(archive,out/'session',argv,60)
    expected,receipt = summary(model)
    verified = joint.verify(out/'session',archive)
    need(encode(actual)==encode(expected)==encode(verified),'round trip did not reproduce the archived decisions')
    tree.save(out/'proof.json',receipt)
    print('Archived byte-echo check, no agent:',receipt)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('model',choices=('2b','8b'))
    ap.add_argument('--echo',type=Path,metavar='ZIP')
    ap.add_argument('--out',type=Path)
    a = ap.parse_args()
    if a.echo:
        need(a.out,'new output root required')
        test_transport(a.model,a.echo,a.out)
    else:
        need(not a.out,'--out requires --echo')
        print(a.model,'published archive only')
        joint.display(check(a.model))
