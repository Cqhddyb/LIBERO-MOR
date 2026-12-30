"""Synthetic simulator for wiring tests. It is NOT a physics model or an agent score."""
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
if (HERE/'vla_diag_rua_explicit_recovery.py').is_file():
    sys.path.insert(0,str(HERE))
else:
    sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_explicit_recovery as h


class Fixture:
    """Two artificial objects already at a tick-280 hand-back. No rendering or datasets."""
    def __init__(self,initial='ap-br'):
        self.session = h.pin(['fake-session',initial])
        self.owner = 'supervisor'
        self.chain = h.pin('fixture chain')
        self.tick = 0
        self.objects = ['cup','bowl']
        self.initial = initial
        self.sites = {}
        self.operations = []
        self.images = (bytes([23])*h.SIZE,bytes([47])*h.SIZE)
        self.streams = dict(atoms={k:'' for k in h.base.ATOMS},fingers={k:'' for k in h.ROLES},
            collateral=dict(contact_ticks=0,by_body=dict(bystander=dict(max_mm=0,max_deg=0,contact_ticks=0,
            within_limits=True)),minimal_effect=True))
        self.events = []
        self.modes = []
        self.motion = []
        self.execute(h.pin('artificial prefix'),('first',initial[1]),lambda *_: None)

        self.boundary = h.clock()

    def stamp(self):
        return dict(session=self.session,owner=self.owner,state=h.pin([self.tick,self.sites]),
                    tick=self.tick,sim_us=self.tick*50_000,chain=self.chain)

    def grant(self,goal,menu,profile):
        return dict(session=self.session,goal=goal,initial=self.initial,menu=menu,objects=list(self.objects),
                    profile=profile,state=self.stamp()['state'],chain=self.chain,images=list(map(h.sha,self.images)),
                    boundary_ns=self.boundary,prefix=self.prefix())

    def prefix(self):
        return h.pin([h.base.segment(self.streams,280),self.events[0]])

    def capture(self):
        return self.images

    def execute(self,token,operation,confirm):
        self.operations.append(operation)
        name,dest = operation
        wait = name=='wait'
        self.events.append([None]*3 if wait else [4,5,6])
        self.modes.append('prefix' if not self.tick else 'idle' if wait else 'move')
        self.motion.append([])
        for t in range(1,281):
            self.tick += 1
            self.owner = token if t<280 else 'supervisor'
            held = not wait and 2<=t<=8
            self.motion[-1].append([.030 if held and t>=5 else 0,.100 if not wait and t>=6 else 0])
            if held:
                self.sites.pop(name,None)
            if not wait and t==9:
                self.sites[name] = dest
            for atom in h.base.ATOMS:
                item = h.ROLES[int(atom[0]=='b')]
                self.streams['atoms'][atom] += '3' if self.sites.get(item)==atom[1] else '0'
            for role in h.ROLES:
                self.streams['fingers'][role] += '3' if role==name and held else '0'
            u = h.IDLE if wait else struct.pack('<7f',.011 if dest=='r' else -.011,0,0,0,0,0,1 if held else -1)
            self.chain = h.advance(self.chain,u)
            confirm(u,u)

    def evidence(self):
        return dict(end=self.stamp(),streams=self.streams,events=self.events,modes=self.modes,motion=self.motion)


def smoke():
    worker = HERE/'example283.py' if (HERE/'example283.py').is_file() else (
        HERE.parent/'codex-283-rua-visual-tool-binding'/'example283.py')
    profile = h.sha(worker.read_bytes().replace(b'\r\n',b'\n'))
    sim = Fixture()
    # A on rotation 2 = flip the first to the basket and send the second to the tray.
    grant = sim.grant('ar-bp',2,profile)
    with TemporaryDirectory() as d,h.wire.worker([sys.executable,'-B','-I','-S',str(worker)],15) as ask:
        doc = h.handback(d,grant,sim,ask)
        h.need((Path(d)/sim.session/'sealed.json').read_bytes()==h.wire.encode(doc)+b'\n','incomplete ledger')
    h.need(doc['arm']=='both' and doc['outcome']['witnessed'] and sim.tick==840 and
           [v['confirmed'] for v in doc['returns']]==[280,280],'smoke failed')
    print('PASS: synthetic JSONL worker, one hand-back, two 280-tick grants; not a policy score')


if __name__=='__main__':
    smoke()
