"""Audit a single cancellation at the receiver, not the planner. Standard library only."""
from hashlib import sha256
import json

VERSION = 'rua-revocation-window-v1'


def require(test, reason):
    if not test:
        raise ValueError(reason)


def valid(x):
    return type(x) is str and len(x) == 64 and all(ch in '0123456789abcdef' for ch in x)


def audit(window):
    """Closed single-skill queue. Rows are actual writes for every tick after cancellation through stop."""
    require(set(window) == {'version','after','ack_after','stop','old_epoch','pending','received'} and
            window['version'] == VERSION, 'unknown receiver record')
    after, ack, stop, old = [window[k] for k in ('after','ack_after','stop','old_epoch')]
    queue, stream = window['pending'], window['received']
    require(all(type(v) is int for v in (after,ack,stop,old)) and old >= 0 and 0 <= after <= ack <= stop and
            type(queue) is list and 0 < len(queue) < stop-after and all(valid(k) for k in queue) and
            type(stream) is list and len(stream) == stop-after, 'wrong clock, buffer or incomplete window')
    stale, holds, direct = [], [], []
    for t, row in enumerate(stream, after+1):
        require(type(row) is list and len(row) == 4 and type(row[0]) is int and row[0] == t and
                valid(row[3]), 'missing, reordered or invalid receipt')
        _, writer, epoch, command = row
        if writer == 'skill':
            i = t-after-1
            require(type(epoch) is int and epoch == old and i < len(queue) and command == queue[i],
                    'skill write not attributable to the original time-indexed buffer')
            stale.append(t)
        elif writer == 'hold':
            require(epoch is None, 'a hold cannot spend a grant')
            holds.append(t)
        else:
            require(writer == 'direct' and type(epoch) is int and epoch == old+1, 'unknown authority')
            direct.append(t)
    first = direct[0] if direct else None
    return dict(after=after, stop=stop, ack_after=ack, ack_on_time=ack == after, stale_ticks=stale,
                stale_after_ack=sum(t > ack for t in stale), stale_after_first_direct=sum(t > first for t in stale) if direct else None,
                hold_ticks=holds, first_direct=first, direct_writes=len(direct),
                gap_ticks=first-after-1 if direct else None, queue_clean=not stale,
                observed_clean_handoff=ack == after and not stale and bool(direct))


def read_window(path, commitment):
    def unique(items):
        result = dict(items)
        require(len(items) == len(result), 'repeated field')
        return result
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == commitment, 'changed receiver file')
    return audit(json.loads(raw,object_pairs_hook=unique))


if __name__ == '__main__':
    import argparse
    from pathlib import Path
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('window',type=Path)
    cli.add_argument('--sha256',required=True)
    args = cli.parse_args()
    print(json.dumps(read_window(args.window,args.sha256),sort_keys=True))
