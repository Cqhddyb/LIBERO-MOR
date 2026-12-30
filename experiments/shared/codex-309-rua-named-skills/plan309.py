"""Public controller fingerprint and pre-dispatch duplicate screen. No model or simulator imports."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
sys.path[:0] = [str(HERE),str(SHARED/'codex-306-rua-return-probes'),str(HERE.parents[2]/'scripts')]
import worker309 as worker
from worker309 import pin, sha, need, skill, wire
import vla_diag_rua_fresh as app
import exam306 as prev


def raw(path):
    return Path(path).read_bytes().replace(b'\r\n',b'\n')


def material():
    base = {k:prev.SOURCES[k] for k in ('snapshot.json','infer283.py')}
    need(worker.BASE==prev.exam284.PEER and app.protocol()=='dafdeedb4562a1d302854811527e781c25d0bd23375301228bf4ade492556987',
         'changed worker or camera profile')
    for m in (skill,wire,worker):
        base[Path(m.__file__).name] = raw(m.__file__)
    return base


SOURCES = material()
DEPLOY = pin({name:sha(data) for name,data in SOURCES.items()})


def unique():
    sys.path.insert(0,str(SHARED/'codex-296-rua-explicit-recovery'))
    import exam296 as old
    docs = [p for api in (old.e,old.exam287,old) for p,_ in api.panels().values()]
    docs += [old.exam292.plan(),*(old.exam.plan(p) for p in prev.PHASES),*(prev.build(p)[0] for p in prev.PHASES)]
    prompts = {sha(q['text'].encode()) for d in docs for q in d['requests']}
    questions = {q['key'] for d in docs for q in d['requests']}
    for phase in prev.PHASES:
        _,log,_ = prev.second.inputs(phase)
        prompts.update(c['prompt'] for c in log['calls'])
        questions.update(c['question'] for c in log['calls'])
    roster = app.v1.p.public()
    need(pin(roster)==app.v1.ROSTER, 'reset roster drift')
    # The second image cannot be known before live execution. Check all possible user prompts instead.
    starts = []
    for q in roster:
        user = app.h.instruction(q['objects'],q['goal'])
        pair = [skill.prompt(user,f) for f in skill.FIELDS]
        first = skill.key(pair[0],q['rgb'])
        need(first not in questions and all(sha(t.encode()) not in prompts for t in pair),'previously asked')
        starts.append([first,sha(pair[1].encode())])
    need(len({v[0] for v in starts})==len(starts)==600,'repeated first packet')
    return dict(previous_prompts=len(prompts),previous_questions=len(questions),positions=len(starts),
                schedule=pin(starts),deploy=DEPLOY,profile=pin(worker.profile()))


if __name__=='__main__':
    print(wire.encode(unique()).decode())
