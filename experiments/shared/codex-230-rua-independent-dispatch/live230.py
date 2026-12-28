"""One new execution per registered input, on the existing four-process fixture."""
from __future__ import annotations

import argparse
import multiprocessing as mp
import os
from pathlib import Path
import sys
from time import monotonic_ns

from plan230 import (LIMIT, MODE, PLAN, fixture, fleet, locked, need, roster, skill, validate)
from vla_diag_rua_ready import Endpoint, Question, ReadyWave


class Lane:
    """This transport is fixed to a single pipe and a single live episode."""
    def __init__(self,slot,ep,peer,ref,origin):
        self.slot, self.ep = slot, ep
        self.link, self.process = peer
        self.ref, self.origin = ref, origin
        self.binding = None
        self.sent = None

    def receive(self):
        pid,slot,ep,start,waiting,text,rgb = fixture.receive(self.link)
        view = self.ref['views'][2]
        need(pid == self.process.pid and (slot,ep) == (self.slot,self.ep) and
             self.origin < start < waiting < monotonic_ns() and text == fixture.prompt(view['opening']),
             'stale observation, wrong slot or request')
        fixture.bank.check_rgb(rgb,view['rgb'])
        self.text,self.rgb = text,rgb
        self.start,self.waiting = start,waiting
        self.binding = Question(str(slot),ep,240,'release',self.ref['packet'],fixture.MENU,start+LIMIT)
        return self.binding

    def current(self):
        need(self.sent is None and self.process.is_alive() and not self.link.poll(), 'slot not waiting')
        return self.binding

    def query(self):
        result = fixture.run_fixture(self.text,self.rgb)
        need(result['question'] == self.binding.packet, 'misrouted reply')
        return result['answer']

    def deliver(self,question,answer):
        need(self.current() == question and monotonic_ns() < question.deadline_ns, 'late or wrong binding')
        self.sent = answer
        self.link.send((self.ep,question.packet,answer))

    def endpoint(self):
        return Endpoint(str(self.slot),self.ep,self.receive,self.query,self.current,self.deliver)

    def complete(self,receipt):
        need(receipt.status == 'sent' and receipt.question == self.binding, 'unconfirmed dispatch')
        row = fixture.receive(self.link)
        need(row['episode'] == self.ep and row['slot'] == self.slot and row['trace']['decision'] == self.sent
             and row['ns']['start'] == self.start-self.origin and row['ns']['waiting'] == self.waiting-self.origin,
             'wrong execution receipt')
        for key in ('ready','submitted','returned','sent'):
            row['ns'][key] = getattr(receipt,key)-self.origin
        return row


def execute(root,bank,part):
    inputs,plan = locked(part),roster(part)
    ctx = mp.get_context('spawn')
    origin = monotonic_ns()
    peers = []
    ledger = dict(plan=PLAN,part=part,waves=[])
    try:
        for i in range(4):
            host,child = ctx.Pipe()
            process = ctx.Process(target=fixture.simulator,args=(root/str(i),bank,i,child,origin))
            process.start()
            child.close()
            peers.append((host,process))
        need(len({p.pid for _,p in peers}) == 4 and
             all(fixture.receive(conn) == (i,p.pid) for i,(conn,p) in enumerate(peers)), 'four peers required')
        for group,ids in zip(inputs['waves'],plan,strict=True):
            index = group['index']
            ports = [Lane(i,ep,peers[i],fixture.forecast(item['branch']),origin)
                     for i,(ep,item) in enumerate(zip(ids['episodes'],group['slots'],strict=True))]
            wave = ReadyWave(p.endpoint() for p in ports)
            for port,item in zip(ports,group['slots'],strict=True):
                port.link.send((item,MODE))
            sent = wave.run()
            rows = [port.complete(receipt) for port,receipt in zip(ports,sent,strict=True)]
            record = dict(index=index,rows=rows)
            skill.save(root/f'wave{index}.json',record)
            ledger['waves'].append(record)
            print(index,'confirmed',len(rows),fleet.pin(record),flush=True)
        for conn,_ in peers:
            conn.send(None)
        for _,p in peers:
            p.join(30)
            need(p.exitcode == 0, 'unclean simulator shutdown')
    finally:
        for conn,p in peers:
            conn.close()
            if p.is_alive():
                p.terminate()
                p.join(10)
    pin = validate(part,ledger)
    skill.save(root/'ledger.json',ledger)
    print('VERIFIED',pin,flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--bank',type=Path,required=True)
    parser.add_argument('--pilot-pin')
    args = parser.parse_args()
    root = args.root.resolve()
    part = 'pilot' if args.pilot_pin is None else 'transfer'
    need(sys.platform == 'linux' and os.environ.get('CUDA_VISIBLE_DEVICES') == '' and
         os.environ.get('LIBGL_ALWAYS_SOFTWARE') == '1' and os.environ.get('GALLIUM_DRIVER') == 'llvmpipe',
         'software renderer only')
    skill.verify_files(True)
    roster(part)
    if part == 'pilot':
        root.mkdir()
    else:
        need({p.name for p in root.iterdir()} == {'pilot'} and
             validate('pilot',fleet.read(root/'pilot'/'ledger.json')) == args.pilot_pin, 'unverified pilot')
    work = root/part
    work.mkdir()
    skill.save(work/'lock.json',dict(plan=PLAN,pilot=args.pilot_pin))
    execute(work,args.bank.resolve(),part)


if __name__ == '__main__':
    main()
