"""Compare the exact observations, physical paths and independent verdicts on both hosts."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_fresh as app
from vla_diag_rua_fresh import v1, pin, need

OLD = 'fbabcd61b665dd3a76730a177f88319d8c7655dfdf041117022ff5a2c30c66f8'
NEW = 'e6b331a51c0f01b678f74b1e5fe750450047185d0b876a51fa9a38a776728fa3'


def invariants(row):
    doc = row['receipt']
    reg = row['registration']
    # Session-bound chains, grants and history hashes MUST be different across plans.
    # Full and partial action/state commitments are session-independent.
    return dict(index=row['index'], initial={k:reg[k] for k in ('objects','initial','state','goal')},
                motion=row['physical'], replay=row['replay'], arm=doc['arm'], outcome=doc['outcome'],
                simulated_us=doc['simulated_us'],
                answers=[{k:d[k] for k in ('field','packet','question','rgb','reply','tick','value')}
                         for d in doc['decisions']],
                ends=[{k:g['end'][k] for k in ('state','tick','sim_us','owner')} for g in doc['returns']])


def match(old, new):
    need(len(old) == len(new) == 4, 'four positions required')
    for i,(left,right) in enumerate(zip(old,new,strict=True)):
        need(left['index'] == right['index'] == i and right['replay']['ticks'] == (280,560,840,840)[i]
             and pin(invariants(left)) == pin(invariants(right)), 'different inputs, replies, motion or verdict')
        need(left['registration']['session'] != right['registration']['session'] and
             all(a['grant'] != b['grant'] and a['history'] != b['history'] and a['end']['chain'] != b['end']['chain']
                 for a,b in zip(left['receipt']['returns'],right['receipt']['returns'],strict=True)), 'reused session')
    return pin(list(map(invariants,new)))


def baseline():
    old = v1.read(v1.HERE/'selftest.json')
    need(pin(old) == '60f897387bfe4eb50eb0ce9b60b162fef7a7db386192b01823de7cff4ab58543' and
         v1.score(old,OLD)['score'] is None and pin(app.freeze('selftest',None,None)) == NEW, 'wrong qualification')
    return old['records']


def verify(submission):
    reference = baseline()
    result = app.score(submission,NEW)
    need([result[k] for k in ('positions','ticks','questions','grants')]==[4,2520,7,9] and
         result['primary_camera']==dict(productions=14,contexts=4,hits=0) and
         result['timing']['worker_per_call'] is result['score'] is None,'unexpected self-test')
    return dict(invariants=match(reference,submission['records']),card=pin(result),ledger=result['digest'])


if __name__ == '__main__':
    if sys.argv[1:] == ['--baseline']:
        print(pin(list(map(invariants,baseline()))))
    else:
        need(not sys.argv[1:], 'unexpected option')
        print(verify(v1.read(HERE/'selftest.json')))
