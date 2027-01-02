"""Identify observable command differences without simulating or inferring intent.

Compare sent and received raw little-endian float32 [T,7] OSC captures. A match
means the bytes are consistent with a transformation, not that it caused them.
"""
import argparse
import json
from math import fsum
from pathlib import Path

if __package__:
    from . import vla_diag_rua_carry_interface as xy
else:
    import vla_diag_rua_carry_interface as xy


def diagnose(source, received, *, first, stop, width):
    options = dict(first=first,stop=stop,width=width)
    # Both must be independently valid traces of the same length. Never trim or pad.
    xy.require(type(source) is bytes and type(received) is bytes and len(source)==len(received),
               'equal-length packed captures required')
    xy.convert(received,'native',**options)
    matches = [m for m in xy.MODES if xy.convert(source,m,**options)[0] == received]
    left,right = [list(xy.ROW.iter_unpack(raw)) for raw in (source,received)]
    changes = []
    for i in range(0,len(source),4):
        if source[i:i+4] != received[i:i+4]:
            changes.append(divmod(i//4,7))
    axes = {}
    for j,name in enumerate(('x','y')):
        pairs = [(a[j],b[j]) for a,b in zip(left[first:stop],right[first:stop],strict=True)]
        diff = [b-a for a,b in pairs]
        sums = [[abs(fsum(diff[i:i+n])) for n in range(1,width+1)] for i in range(0,len(diff),width)]
        axes[name] = dict(samples=len(pairs),nonzero=sum(a!=0 for a,b in pairs),
                          erased=sum(a!=0 and b==0 for a,b in pairs),reversed=sum(a*b<0 for a,b in pairs),
                          max_partial_sum=max(map(max,sums)),max_whole_sum=max(row[-1] for row in sums))
    outside = sum(not first<=t<stop or j>=2 for t,j in changes)
    return dict(sent=xy.sha(source),received=xy.sha(received),ticks=len(left),**options,
                bit_exact=source==received,consistent_with=matches,
                identification='none' if not matches else 'unique' if len(matches)==1 else 'ambiguous',
                first_difference=list(changes[0]) if changes else None,changed_scalars=len(changes),
                off_target_changes=outside,axes=axes)


def configure(cli):
    cli.add_argument('sent',type=Path)
    cli.add_argument('received',type=Path)
    for key in ('first','stop','width'):
        cli.add_argument('--'+key,required=True,type=int)
    cli.add_argument('--require-native',action='store_true',help='exit nonzero on any byte difference')


def run(args):
    xy.require(not args.sent.samefile(args.received),'provide two separate capture files')
    report = diagnose(args.sent.read_bytes(),args.received.read_bytes(),first=args.first,stop=args.stop,width=args.width)
    print(json.dumps(report,sort_keys=True,allow_nan=False,separators=(',',':')))
    if args.require_native and not report['bit_exact']:
        raise SystemExit(1)
    return 0


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    configure(cli)
    try:
        run(cli.parse_args())
    except (ValueError,OSError) as exc:
        cli.error(str(exc))
