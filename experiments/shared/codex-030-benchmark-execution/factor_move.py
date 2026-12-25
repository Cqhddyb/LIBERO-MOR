"""07c4 only: move 23 complete blocks from the stopped 07c3 lanes, never partial rows."""
from __future__ import annotations

import argparse
from pathlib import Path

import factor_dispatch as dispatch
from dev_home import require
from factor_eval_spec import run_keys
from factor_integrity import digest_file

TRAINING = '2a1cc2646d5e444c4817e21c397abb7464f3964da19ca91cbff1065c654fb6cb'
INPUTS = '227e31a02c6620c77eb977ddad247c4d6053c3eaa130d35eaf22e8e68b6e7397'
LOGS = ('99d1fff05cc56ba84f22e2bdcbfa7a42ae90322f5b23d3c65abc5b448d737b68',
        'b1cd6d8d5dd0d80c8ac0733bbdca93ee48152f56e6886f4a87acf12ef0e14273')
# In execution order within each 07c3 lane, after the nine original rechecks.
COMPLETED = {
    **dispatch.MIGRATED,
    ('A1D0',60701,1200): 'd1a4d5868368492899d131a3b722316b63fbbb4f330393ee01cf3b42e1c8ec4d',
    ('A0D1',60703,1200): '2c8112a7d8925459d5a85445c1728b358311407b567e5208e8683b16ab4e1aea',
    ('A0D0',60702,1200): '2609ee3e7f4192f982a18c8cf4bee33031d513653357575b3ac3b0ea831eeaf2',
    ('A0D0',60701,450): '5b82412314a44c1310791f2669f5e0be39bb1106ed59674f9b9da2d04279a41d',
    ('A1D1',60703,450): '1d7969334bcb1ba09326644d9973f7399a9b14335ad004c555199d2298732176',
    ('A1D0',60702,450): 'f784e8f241027617c074fce37a43bd3a46303748d25c17b36116847b7baf67ec',
    ('A1D0',60701,450): 'b553f4d8047cb34f044f44e5f228b44f5f19d959f083f05652cedf3c73e7e3ae',
    ('A1D1',60702,1200): '71223d7ca44547391cad2f37103b11af7c6a0efe09b2bc1e91c63b125a266bd5',
    ('A1D1',60701,1200): 'bdf2f4b98f13c7fd41f227ece8893629592f10868227c3913afc04df4f9e7202',
    ('A1D0',60703,450): '591592d36e9206af58617739b6931622d399f873a7d0f7bdff2797bee0b9bd69',
    ('A0D1',60702,450): 'f9dde8e555eac7f30ef13d3913fda3c3132ff69384758db5a635883681ea5b47',
    ('A0D1',60701,450): '7a0e2fe0ad4f8b7caa31e76e6c5e0dfb23a064cb68987828d6e8a38068cfe6d0',
    ('A0D0',60703,450): 'b7e38efb3f64438ecc66588e836b90a3388a49e7a8793121a25ef200f02544d4',
    ('A1D1',60702,450): '0229cf0870091d43d7f720d3bbc81442aeb267e7021afc421de61059023236e7',
}
PENDING = (('A0D1',60703,450), ('A1D1',60701,450), ('A0D0',60702,450))


def check_schedule():
    left, right = dispatch.migration_lanes()
    require(left[7:] == list(PENDING[::2]) and right[7:] == list(PENDING[1::2]) and
            set(COMPLETED) == {*dispatch.MIGRATED, *left[:7], *right[:7]} and
            len(set(COMPLETED.values())) == len(COMPLETED) == 23 and
            sorted([*COMPLETED, *PENDING]) == sorted(run_keys()), 'Invalid 07c4 partition')


def check_stop(logs):
    check_schedule()
    require(not logs.is_symlink() and digest_file(logs/'inputs.sha256') == INPUTS, 'Source input manifest')
    for tag, code in [('pre',0), ('job',1), ('part0',143), ('part1',143)]:
        path = logs/(tag+'.exit')
        require(not path.is_symlink() and path.read_bytes() == f'{code}\n'.encode(), 'Source exit status')
    for i, schedule in enumerate(dispatch.migration_lanes()):
        path = logs/f'part{i}.log'
        require(not path.is_symlink() and digest_file(path) == LOGS[i], 'Source log ID')
        events = [line.split() for line in path.read_text(encoding='utf8').splitlines()
                  if line.startswith(('START ', 'RECHECK ', 'AUDITED '))]
        expected = []
        for key in list(dispatch.MIGRATED)[i::2] + schedule[:7]:
            expected.append(['RECHECK' if key in dispatch.MIGRATED else 'START', *map(str, key)])
            expected.append(['AUDITED', *map(str, key), COMPLETED[key]])
        expected.append(['START', *map(str, schedule[7])])
        require(events == expected, 'Source execution order')


def execute(args):
    require(__debug__ and digest_file(args.report) == TRAINING, 'Training ID')
    check_stop(args.logs)
    if args.prior is not None:
        require(args.gpu is None, 'No GPU during preparation')
        dispatch.preflight(args.training, args.report)
        dispatch.copy_verified(args.report, args.prior, args.out, COMPLETED)
        return
    require(args.lane in range(3) and args.gpu == args.lane and args.base and args.worker_python,
            'Require registered 07c4 lane, device and worker')
    require(args.out.is_dir() and not args.out.is_symlink(), 'Invalid prepared root')
    for key in COMPLETED:
        dispatch.recheck(args.report, args.out, key, COMPLETED)
    print('RECHECKED_PREFIX', len(COMPLETED), flush=True)
    dispatch.run_blocks(args, [PENDING[args.lane]])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('logs', 'training', 'report', 'out'):
        parser.add_argument('--'+name, type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--prior', type=Path)
    mode.add_argument('--lane', type=int, choices=range(3))
    parser.add_argument('--gpu', type=int)
    parser.add_argument('--base', type=Path)
    parser.add_argument('--worker-python')
    execute(parser.parse_args())
