"""Organizer-side lifetime of the remaining five native pilot pairs. No remote commands or resource selection.

The external organizer owns authenticated, bounded pipes, admission and two live device leases.
It must interrupt both pipes upon loss of eligibility, device ownership or deadlines, including
while blocked inside OS I/O. It must also preserve the same append-only journal across failures.
"""
from contextlib import ExitStack
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import duplex463 as wire
from duplex463 import host, require, pin, line, read_line, send, check_handshake


def identities(plan, trials):
    keys = [j['key'] for j,r,t in trials]
    require(pin(plan)==wire.PLAN and len(keys)==len(set(keys))==len(host.SLOTS) and
            [j for j,r,t in trials]==[plan['jobs'][i] for i in host.SLOTS] and
            tuple(j['slot'] for j,r,t in trials)==host.SLOTS, 'not the remaining five pilot pairs')
    actor = plan['actor']
    handles = dict(policy=pin(['native-physical-episode-service',actor,keys]),
                   physics=pin(['native-physical-episode-host',actor,keys]))
    require(len(set(handles.values()))==2 and not set(handles.values()).intersection(
            {j['key'] for j in plan['jobs']}.union(plan['blocked_other_keys'])), 'service identity collision')
    return handles


def once(kit, journal, authorization, check, start, verify_worker, finish, interrupt):
    """Run after both leases have been validated, never retry.

    check(stage) validates the release, active watchdog, STOP flags and expected device state.
    start(role) returns a supervised process with binary pipes; it cleans up any failed spawn.
    verify_worker validates ownership and adapter identity independently of the greeting.
    finish(role, proc) closes input and checks clean exit, empty tail, logs and device release.
    interrupt is idempotent and only affects this invocation's own unfinished children.
    """
    plan, trials = host.roster(kit)
    roles = identities(plan,trials)
    require(authorization==roles, 'unapproved services')
    running, done = {},{}

    def launch(role):
        check('pre-'+role)
        key = roles[role]
        done[role] = journal.claim(key,key,None,line(dict(role=role,plan=wire.PLAN)))
        check('start-'+role)
        running[role] = proc = start(role)
        return proc

    def guard():
        check('active')
        require(all(worker.poll() is None for worker in running.values()), 'early endpoint exit')

    def request(data):
        guard()
        send(motor.stdin,data)
        reply = read_line(motor.stdout,65536)
        guard()
        return reply

    try:
        motor = launch('policy')
        hello = read_line(motor.stdout,4096)
        check_handshake(hello,plan['actor'])
        require(verify_worker(motor,hello) is True and motor.poll() is None, 'unverified policy')
        physical = launch('physics')
        result = wire.coordinate(kit,physical.stdout,physical.stdin,hello,journal,guard,request)
        for role in ('physics','policy'):
            check('close-'+role)
            proc = running[role]
            require(finish(role,proc) is True and proc.poll()==0, 'unclean endpoint close')
            del running[role]
        check('closed')
        for close in done.values():
            close(line(dict(seal=result['seal'],plan=wire.PLAN)))
        return result
    finally:
        with ExitStack() as cleanup:
            for proc in running.values():
                cleanup.callback(interrupt,proc)
