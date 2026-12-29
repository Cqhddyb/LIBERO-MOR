"""Freeze the maximum reachable packet set. Only selected questions may be issued."""
import argparse
from collections import Counter
from functools import lru_cache
import itertools
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-274-rua-tree-moe'),str(HERE.parents[2]/'scripts')]
import infer275 as worker
import exam274 as host
import vla_diag_rua_clarify as policy
from exam274 import need, tree, wire, pin, sha, encode, old, skill


@lru_cache(None)
def picks():
    return policy.inherited(old.bank())


def route(split,ask):
    rows,choices = policy.play(old.bank(),split,picks(),ask)
    return policy.validate(rows,split),choices


def walk(split,ask):
    return route(split,ask)[1]


def possibilities(split,images=None):
    """All legal suffixes. Hash the menu and views but never send a counterfactual just to fill a table."""
    bank = old.bank()
    entries = {}
    layouts = set()
    for case in policy.cases(split):
        layouts.add(case.init)
        first = picks()[bank.question(case,[])[0]]
        for clear,resolved in itertools.product((True,False),repeat=2):
            for n in (0,1,2):
                for path in itertools.product(*wire.OPTIONS[1:1+n]):
                    h = [first,*path]
                    stage,key,text,rgb = policy.message(bank,case,h,clear,resolved)
                    need(key!=bank.question(case,h)[0] and text.count(policy.UNCLEAR)==int(not clear),
                         'old prompt or changed update')
                    need(text.count('\nUser clarification: ')==int(resolved),'resolution leak')
                    if not clear and not resolved:
                        twin, = [x for x in policy.cases(split) if x.init==case.init and x.item==case.item and
                                 x.fault==case.fault and x.switch!=case.switch]
                        need(policy.message(bank,twin,h,False,False)==(stage,key,text,rgb),'unasked intent leak')
                    record = dict(stage=stage,text=sha(text.encode()),views=rgb)
                    need(entries.setdefault(key,record)==record,'reused digest')
                    if images is not None:
                        line = tree.payload(text,images[tree.pixel_id(rgb)])
                        need(worker.unpack(line[:-1])[:3]==(stage,key,text),'not accepted by worker')
    need(layouts==({0} if split=='dev' else {1,2,3,4}),'wrong development split')
    return entries


def plan(images=None):
    frames = {s:possibilities(s,images) for s in ('dev','transfer')}
    need(not frames['dev'].keys()&frames['transfer'].keys() and worker.MENU==policy.MENU,'split collision or menu')
    sources = {p.name:sha(p.read_bytes().replace(b'\r\n',b'\n'))
               for p in [Path(policy.__file__),Path(host.__file__),Path(__file__),Path(tree.__file__)]}
    return dict(schema=policy.VERSION,roster=old.ROSTER,prior_pickups=picks(),sources=sources,
                worker=worker.profile(),modes=list(policy.MODES),max_distinct={s:len(v) for s,v in frames.items()},
                possible={s:pin(v) for s,v in frames.items()},cases={s:[x.key for x in policy.cases(s)] for s in frames})


def locked():
    doc = plan()
    need(pin(doc)==pin(skill.read(HERE/'plan.json')),'protocol changed')
    return pin(doc)


def verify(doc,prior=(),images=None):
    return host.bind(doc['split'],doc,worker.profile(),walk,locked(),images,prior,worker.GATE)


def transcript(split,answers):
    rows,used = route(split,lambda _,key,*args:answers[key])
    need(used==answers,'missing, duplicate or unreachable answer')
    return rows


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--archive',type=Path)
    parser.add_argument('--write',action='store_true')
    args = parser.parse_args()
    data = plan(tree.read_images(old.bank(),args.archive) if args.archive else None)
    if args.write:
        tree.save(HERE/'plan.json',data)
    print('protocol',locked(),'worker',pin(worker.profile()),'maximum reachable union',data['max_distinct'])
