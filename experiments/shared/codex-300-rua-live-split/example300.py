"""No physics, checkpoint or target scores: two synthetic camera hand-backs over JSONL."""
import base64
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]/'scripts'),str(HERE.parent/'codex-296-rua-explicit-recovery')]
import vla_diag_rua_live_split as live
from example296 import Fixture

h,wire = live.h,live.wire


class Demo(Fixture):
    def __init__(self,initial='ap-br'):
        self.initializing = True
        super().__init__(initial)
        self.initializing = False
        self.reads = []

    def execute(self,*args):
        if not self.initializing:
            super().execute(*args)

    def capture(self):
        self.reads.append(self.tick)
        return tuple(bytes([offset+self.tick//280])*h.SIZE for offset in (20,50))

    def registration(self,goal='ap-br'):
        return dict(session=self.session,state=self.stamp()['state'],chain=self.chain,initial=self.initial,
                    goal=goal,profile=h.pin('example'),objects=list(self.objects))


def answer(line,value):
    data = json.loads(line,object_pairs_hook=wire.strict_object)
    h.need(set(data)=={'rgb','text'} and line==wire.encode(data)+b'\n','unexpected information')
    rgb = base64.b64decode(data['rgb'],validate=True)
    h.need(len(rgb)==2*h.SIZE,'incomplete pixels')
    key = h.question(data['text'],[h.sha(rgb[:h.SIZE]),h.sha(rgb[h.SIZE:])])
    return wire.encode(dict(question=key,answer=value))+b'\n'


def smoke():
    sim = Demo()
    reg = sim.registration()
    with TemporaryDirectory() as d, wire.worker([sys.executable,'-I','-B','-S',str(HERE/'example300.py'),
                                               'respond'],15) as ask:
        row = live.run(d,reg,sim,ask)
        h.need(live.verify(reg,row) and row['outcome']['witnessed'] and sim.reads==[280,280,560,560],
               'wrong synthetic hand-back')
        return row


if __name__=='__main__':
    if sys.argv[1:]==['respond']:
        for b in ('false','true'):
            sys.stdout.buffer.write(answer(sys.stdin.buffer.readline(530001),b))
            sys.stdout.buffer.flush()
    else:
        print('Synthetic ticks:',smoke()['simulated_us']//50000)
