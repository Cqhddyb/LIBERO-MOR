"""Ordered host-to-OFT relay. No process launcher, listener, task grants or automatic retries."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import transport459 as wire
from transport459 import H, N, EXT, WRIST, PROP, panel, pin, require, sha


def store(path, raw):
    with path.open('xb') as f:
        require(f.write(raw)==len(raw),'short journal write')
        f.flush()
        os.fsync(f.fileno())


class Journal:
    """One private, evaluator-controlled root across workers. Cannot discover omitted stores."""
    def __init__(self, root, history):
        self.root = root
        self.roots = (root,*history)
        require(len(set(self.roots))==len(self.roots) and all(p.is_absolute() and not p.is_relative_to(panel.ROOT)
                and p.resolve(strict=True)==p and p.is_dir() and not p.is_symlink() for p in self.roots),
                'journal must be a separate canonical private directory')

    def claim(self, key, owner, offset, data):
        require(panel.digest(key) and panel.digest(owner) and (offset is None or type(offset) is int and
                offset in range(0,N,H)), 'wrong claim')
        require(all(not os.path.lexists(p/x) for p in self.roots for x in (key,'STOP')), 'spent or stopped')
        dest = self.root/key
        dest.mkdir(mode=0o700,exist_ok=False)
        store(dest/'request',data)
        store(dest/'spent',panel.entry.gate.encode(dict(owner=owner,offset=offset,request=sha(data))))
        def complete(raw):
            store(dest/'reply',raw)
        return complete


def read_packet(stream, reset):
    """Bounded framing. Read two native images only after validating the command kind."""
    line = stream.readline(8193)
    require(0<len(line)<=8192 and line.endswith(b'\n'),'short or oversize request')
    if reset:
        require(line==wire.RESET, 'not a reset')
        return line
    header = panel.load(line)
    require(type(header) is dict and list(header)==['op','state','views'] and header['op']=='predict'
            and header['views']==[EXT,WRIST] and type(header['state']) is dict and
            list(header['state'])==['instruction',*PROP] and
            json.dumps(header,allow_nan=False).encode()+b'\n'==line,'invalid policy-facing header')
    frames = stream.read(2*wire.IMAGE)
    require(len(frames)==2*wire.IMAGE, 'incomplete sensor packet')
    return line+frames


class Relay:
    """Run once per already-authorized trial. Callbacks provide guarded binary pipes and timeouts.

    `guard` must check both private endpoints, device ownership, release and stop conditions.
    `request` accepts only native worker bytes. The model never sees the ticket, key or journal.
    `deliver` must either send the entire reply to the host or raise, never retry.
    """
    def __init__(self, plan, slot, record, actual, hello, journal, guard, request, deliver):
        require(pin(plan)==wire.PLAN and type(slot) is int and 0<=slot<len(plan['jobs']) and
                pin(record)==plan['records'][slot], 'invalid panel or slot')
        self.text = panel.entry.gate.admit(record,actual)
        self.actor = plan['actor']
        self.expected = dict(actual['rgb'])
        self.owner = panel.trial_key(record['task'],self.actor)
        require(self.owner==plan['jobs'][slot]['key'],'wrong job')
        wire.check_handshake(hello,self.actor)
        self.seen = set(plan['blocked_other_keys'])
        self.journal,self.guard,self.request,self.deliver = journal,guard,request,deliver
        self.index = -1
        self.rows = []
        self.commands = sha256()
        self.stopped = False

    def step(self,stream):
        require(not self.stopped and self.index<N//H,'closed or failed relay')
        self.stopped = True
        reset = self.index==-1
        data = read_packet(stream,reset)
        offset = None if reset else self.index*H
        key = pin(['reset',self.owner]) if reset else wire.packet_id(self.actor,data,self.text)
        if offset==0:
            require(wire.screen(data)==self.expected,'wrong first image')
        require(key not in self.seen,'duplicate packet')
        self.seen.add(key)
        self.guard()
        complete = self.journal.claim(key,self.owner,offset,data)
        self.guard()
        start = perf_counter_ns()
        raw = self.request(data)
        elapsed = perf_counter_ns()-start
        require(type(raw) is bytes and 0<len(raw)<=65536,'invalid worker frame')
        complete(raw)
        row = dict(key=key,offset=offset,request=sha(data),response=sha(raw),exchange_ns=elapsed)
        if reset:
            require(raw==wire.ACK,'reset not acknowledged')
        else:
            chunk, ms = wire.decode(raw)
            buf = chunk.tobytes()
            row.update(block=sha(buf),worker_ms=ms)
            self.commands.update(buf)
        self.guard()
        self.deliver(raw)
        self.rows.append(row)
        self.index += 1
        self.stopped = False

    def close(self,host_receipt):
        require(not self.stopped and self.index==N//H,'partial or repeated close')
        self.stopped = True
        self.guard()
        expected = dict(wire_views=self.expected,packets=[r['request'] for r in self.rows[1:]],
                        actions=self.commands.hexdigest())
        require(pin(host_receipt)==pin(expected),'host and relay disagree on sensor packets or motion')
        return dict(trial=self.owner,transport=expected,exchanges=list(self.rows))
