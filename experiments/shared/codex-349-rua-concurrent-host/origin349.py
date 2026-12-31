"""Deterministic, synthetic provenance tests; no inference, simulation or credential access."""
import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
sys.path.insert(0,str(HERE))
import vla_diag_rua_proprio_origin as origin
from vla_diag_rua_proprio_origin import one, oc, pin, require
from single_example333 import Display, fixture
from open_worker333 import Observation
from probe349 import Probe


def episode(i):
    return pin(['synthetic-349b',i])


class Source(Display):
    def __init__(self, i, fault=None):
        super().__init__(episode(i))
        self.scene = int(i==2)
        self.samples = []
        self.fault = fault
        self.save()

    def position(self):
        return one.Stamp(self.episode,self.ticks,pin([self.scene,self.ticks,self.moved]))

    def save(self):
        self.samples.append(origin.freeze(self.position(), super().proprio()))

    def step(self, command):
        super().step(command)
        self.save()

    def measured_proprio(self):
        if self.ticks==10 and self.fault is not None:
            return self.fault
        return self.samples[-1]


def identity(i, mode):
    return oc.plan(i,pin(['synthetic',mode,i]),fixture.TEXT,pin('349B-upper'),pin('349B-skill'))


def callbacks(store, source, guarded, i, mode, calls):
    roles = [Probe(r) for r in ('upper','skill')]
    def upper(p):
        calls.append('upper')
        return p.digest(),*roles[0](Observation(*p))
    def skill(p):
        calls.append('skill')
        return p.digest(),roles[1](Observation(*p))
    return one.execute(store,identity(i,mode),'takeover',fixture.TEXT,episode(i),
                       origin.Guard(source,episode(i)) if guarded else source,upper,skill,clock=fixture.LogicalClock())


def run(store, i):
    src = Source(i)
    gate = origin.Guard(src,episode(i))
    reg = identity(i,'pipes')
    argv = [sys.executable,'-B','-I',str(HERE/'probe349.py')]
    tape, wire, record = one.execute_pipes(store,reg,'takeover',fixture.TEXT,episode(i),gate,
                                           argv+['upper'],argv+['skill'])
    ledger = gate.receipt(reg,wire,record)
    ref, baseline, other = callbacks(store, Source(i), False, i, 'baseline', [])
    require(tape.tobytes()==ref.tobytes() and other['states']==record['states'] and
            record['delivered']['observations']==other['delivered']['observations'] and
            all(all(a[k]==b[k] for k in ('packet','delegate','writer','upper','skill','applied')) for a,b in
                zip(wire['rows'],baseline['rows'],strict=True)), 'guard changed the actual control')
    return src.samples, reg, wire, record, ledger


def exercise(store):
    lanes = [run(store,i) for i in range(3)]
    samples = [l[0] for l in lanes]
    counts = dict(positive=0,foreign=0,previous=0,wrong_state=0,only_episode_differs=0)
    for i, rows in enumerate(samples):
        for t, sample in enumerate(rows):
            stamp = sample.stamp
            origin.accept(stamp,sample)
            counts['positive'] += 1
            wrong = [('foreign',lane[t]) for j,lane in enumerate(samples) if i!=j]
            if t:
                wrong.append(('previous',rows[t-1]))
            wrong.append(('wrong_state',sample._replace(stamp=stamp._replace(state=pin('other-state')))))
            for name, other in wrong:
                require(sample.fields==other.fields,'negative must preserve values')
                try:
                    origin.accept(stamp,other)
                except ValueError as exc:
                    require(str(exc)=='wrong episode, tick or physical state','unrelated error')
                else:
                    raise ValueError('accepted foreign sample')
                counts[name] += 1
                if name=='foreign' and other.stamp.state==stamp.state:
                    counts['only_episode_differs'] += 1
    # A rejection after physical actuation leaves an ambiguous last host ticket.
    wrong = Source(0,samples[1][10])
    calls = []
    try:
        callbacks(store,wrong,True,0,'crosswire',calls)
    except oc.Interrupted as error:
        r = error.record
        require(str(error.__cause__)=='wrong episode, tick or physical state' and
                r['stop']=='unknown_execution' and r['executed'] is None and
                len(wrong.actions)==10 and wrong.reads==[0] and calls==['upper','skill'], 'unexpected interruption')
        stopped = dict(simulator_steps=len(wrong.actions),captures=len(wrong.reads),responses=len(calls),
                       stop=r['stop'],host_acknowledged=r['acknowledged'],host_executed=r['executed'])
    else:
        raise ValueError('foreign observation reached the next decision')
    return dict(schema='proprio-origin-synthetic-349b',synthetic=True,score=None,counts=counts,
                decisions=sum(len(l[2]['rows']) for l in lanes),measured=sum(map(len,samples)),
                sample_streams=[pin(l[-1]['rows']) for l in lanes],interrupted=stopped)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--write',action='store_true')
    args = cli.parse_args()
    with TemporaryDirectory() as store:
        doc = exercise(store)
    path = HERE/'origin.json'
    if args.write:
        with path.open('xb') as stream:
            stream.write(oc.encode(doc)+b'\n')
    require(oc.encode(doc)==oc.encode(oc.read(path)),'synthetic results differ')
    print(doc,pin(doc))
