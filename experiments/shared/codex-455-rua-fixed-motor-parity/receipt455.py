"""Offline OFT motor commissioning: inspect a public report, or reproduce it from private receipts."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import commission455 as c
from commission455 import canonical, digest, need, read, sha

RELEASE = 'a0793b5c8118da5463247eda4e8ba438e40013cfdd431a625d6e192469357fbd'
SERVICE = '3cc2f52c96c8caacd864bc18e90f6db8aa32c56579f2c16343281404e7501fbc'
TOOLS = '7cecb9af37ca0223e7e35b238f728d2a78bde38f90439d820089fc40b437beb3'
ISSUER = 'a46bfd82af3b6bc4024b00e89e503c97d180a6edf44885d79eea3f69eae308d2'
ANSWER = 'dc7faaa790dc73eda14e2f69b2962377a9405921c0a734f7f75bc627d463f5dc'
SEAL = '1b21e10766432d4e40cdc27dfa648c8d0aba22fb7569bb95895ee95d915a69d8'


def design():
    spec = c.design()
    need(canonical(spec)==canonical(read(HERE/'commission.json')) and digest(spec)==RELEASE
         and c.service_id(spec)==SERVICE,'wrong deployment plan')
    return spec


def private(root,spec):
    """Organizer only. No service start, reset, request, GPU or simulator. Do not publish the store."""
    need(root.is_absolute() and root.resolve(strict=True)==root and not root.is_relative_to(c.ROOT)
         and {d.name for d in root.iterdir()}=={SERVICE,'receipt',*spec['keys']},'wrong private ledger')
    meta = root/'receipt'
    need(meta.resolve(strict=True)==meta and {f.name for f in meta.iterdir()}==
         {'dispatch','ready','stderr','closed','readback'},'incomplete worker ledger')
    dispatch = read(meta/'dispatch')
    need(all(dispatch.get(k)==v for k,v in dict(rev='eac09309',issuer=ISSUER,service=SERVICE,
         release=RELEASE,transport=TOOLS).items()),'wrong dispatch')
    ready = read(meta/'ready')
    pid = ready['pid']
    log = (meta/'stderr').read_bytes().splitlines()
    need(type(pid) is int and pid>0 and log[-2:]==[f'attested native worker {pid}'.encode(),b'native worker complete']
         and ready['handshake']==sha((root/SERVICE/'handshake').read_bytes()),'wrong worker')
    need(read(meta/'closed')==dict(pid=pid,exit=0,answers=ANSWER),'unclean shutdown')
    # These are the identity of the original hidden preflight kit, NOT model query counters.
    kit = dict(digest=TOOLS,files=5,hidden=True,offline=True,unissued=True,verifier=True)
    need(read(meta/'readback')==dict(before=kit,after=kit,answers=ANSWER),'unverified postflight')
    answers = c.inspect(root,spec,RELEASE)
    need(digest(answers)==ANSWER,'different fixed replies')
    return answers


def produce(root,spec):
    answers = private(root,spec)
    _,tape = c.motor.verify(spec['plan'],answers)
    replay = c.motor.replay(spec['plan'],answers)
    return dict(release=RELEASE,service=SERVICE,authorization='eac09309',native_calls=len(answers['blocks']),
                resets=1,warmup=0,synthetic_sensors=True,autonomous_decisions=0,
                native_rows=len(tape)//28,native_bytes=len(tape),native_sha256=sha(tape),replay=replay)


def audit(data,spec):
    """No raw actions here. Recompute every schedule count and compare all reported byte commitments."""
    r = data['replay']
    body = dict(release=RELEASE,service=SERVICE,authorization='eac09309',native_calls=35,resets=1,warmup=0,
                synthetic_sensors=True,autonomous_decisions=0,native_rows=280,native_bytes=7840,
                native_sha256=data['native_sha256'],replay=r)
    need(canonical(body)==canonical(data) and c.motor.valid(data['native_sha256']),'incorrect motor scope')
    plan = spec['plan']
    sources = {Path(k).name:v for k,v in spec['sources'].items()
               if k.endswith('replay455.py') or k.startswith('scripts/') and not k.endswith('/vla_diag_worker.py')}
    expected = dict(protocol=plan['protocol'],policy=plan['policy'],demo=False,plan=spec['pin'],answers=ANSWER,
                    sources=sources,blocks=35,width=8,routes={},new_inferences=0,physical_trials=0,
                    certified=False,success=None,pace=None)
    # Use closed-form counts independent of the host and of the command contents.
    for name,delegations,takeovers in [('direct',0,0),('delegate',35,0),('alternate',18,17)]:
        end = int(delegations>0)
        counts = {role:dict(blocks=n,proposed=8*n,delivered=8*n,discarded=0)
                  for role,n in [('direct',35-delegations),('skill',delegations)]}
        expected['routes'][name] = dict(ticks=280,widths={'direct':8,'skill':8} if end else {'direct':8},
            decisions=35,counts=counts,proposed=data['native_sha256'],applied=data['native_sha256'],
            last=dict(writer='skill' if end else 'direct',used=8),
            camera=dict(requests=70+2*delegations,captures=70,hits=2*delegations),returns=delegations,
            terminal_returns=end,can_act_after_return=delegations-end,next_direct=takeovers,
            delegated_again=delegations-end-takeovers,continuous_grip_ticks=0)
    need(canonical(expected)==canonical(r),'incorrect schedule, implementation or native commitment')
    return digest(data)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--store',type=Path,help='optional trusted original store, read only, never upload')
    args = cli.parse_args()
    spec = design()
    data = read(HERE/'oft.json')
    need(audit(data,spec)==SEAL,'receipt differs')
    if args.store:
        need(canonical(data)==canonical(produce(args.store,spec)),'private worker or RUA playback drift')
    print('Private replies + RUA pipes' if args.store else 'Public counts and commitments only (no raw actions)')
    print(c.motor.window.text(data['replay']['routes']))
    print('35 original OFT calls; 0 new inferences; native 280 x 7 float32:',data['native_sha256'])


if __name__=='__main__':
    main()
