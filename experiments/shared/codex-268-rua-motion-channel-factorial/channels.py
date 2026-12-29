"""Disconnected reference recount and transport test. Never sends commands or awards physical credit."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
CURRENT = 'codex-268-rua-motion-channel-factorial'
PREVIOUS = 'codex-252-rua-learned-command-fidelity'
ARMS = ('original','xyz','rot','both')
LOGS = ('requested',)+tuple(k+'_'+point for k in ARMS for point in ('decoded','applied'))


def need(ok,why):
    if not ok:
        raise ValueError(why)


def unique(entries):
    data = dict(entries)
    need(len(entries)==len(data),'duplicate entry')
    return data


def layout():
    if HERE.name==CURRENT and (HERE.parents[2]/'scripts').is_dir():
        return HERE,HERE.parent/PREVIOUS,HERE.parents[2]/'scripts'
    manifest = HERE/'checksums.json'
    need(manifest.is_file() and not manifest.is_symlink(),'missing package manifest')
    hashes = json.loads(manifest.read_bytes(),object_pairs_hook=unique)
    names = {'channels.py','README.md','vla_diag_rua_axis_codec.py','vla_diag_rua_command_codec.py',
             *(CURRENT+'/'+v for v in ('independent268.py','plan.json.gz','pilot.json.gz','rest.json.gz','card.json')),
             *(PREVIOUS+'/'+v for v in ('check_transport.py','independent252.py','plan.json','tapes.json','card.json',
                                        'control.json.gz','pilot.json.gz',*(f'shard{k}.json.gz' for k in range(6))))}
    need(set(hashes)==names,'wrong manifest')
    for name in names:
        path = HERE/name
        need(path.resolve(strict=True)==path and path.is_file() and sha256(path.read_bytes()).hexdigest()==hashes[name],
             'unverified package file')
    return HERE/CURRENT,HERE/PREVIOUS,HERE


def verify():
    current,previous,_ = layout()
    sys.path.insert(0,str(current))
    import independent268 as reader
    report = reader.rebuild()
    check = reader.fingerprint(report)
    need(reader.fingerprint(reader.parse((current/'card.json').read_bytes()))==check and
         reader.fingerprint(reader.parse((previous/'card.json').read_bytes()))==report['parent'],'card mismatch')
    reference = {k:{m:v['metrics']['strict'] for m,v in scales.items()} for k,scales in report['per_source'].items()}
    return dict(card=check,paired_starts=report['paired_starts'],reference=reference,external=None)


def logs(folder):
    import numpy as np
    need(folder.is_dir() and not folder.is_symlink(),'expected local folder')
    names = {name+'.npy' for name in LOGS}
    need({f.name for f in folder.iterdir()}==names,'expected exactly nine local arrays')
    paths,result = [],{}
    for k in LOGS:
        p = folder/(k+'.npy')
        need(not p.is_symlink() and p.is_file() and 0<p.stat().st_size<=32768 and
             not any(p.samefile(other) for other in paths),'missing, indirect or aliased log')
        with p.open('rb') as stream:
            need(stream.read(6)==b'\x93NUMPY','not an npy file')
            stream.seek(0)
            # Validate dimensions and byte count before allocating or reading the payload.
            version = np.lib.format.read_magic(stream)
            need(version in ((1,0),(2,0)),'unsupported array version')
            reader = np.lib.format.read_array_header_1_0 if version==(1,0) else np.lib.format.read_array_header_2_0
            shape,fortran,dtype = reader(stream)
            need(shape==(280,7) and dtype==np.dtype('<f4') and not fortran,'expected C-order float32 [280,7]')
            raw = stream.read()
            need(len(raw)==280*7*4,'truncated or trailing bytes')
            result[k] = np.frombuffer(raw,dtype='<f4').reshape(shape)
        paths.append(p)
    return result


def measure(folder,mode):
    _,previous,modules = layout()
    sys.path[:0] = [str(previous),str(modules)]
    import vla_diag_rua_axis_codec as split
    from check_transport import difference
    import numpy as np
    values = logs(folder)
    for v in values.values():
        split.check(v)
    need(mode in split.SCALES,'unknown scale')
    raw = values['requested']
    expected = {'original':raw}
    for axis in ('xyz','rot'):
        y = split.transform(raw,axis,mode)
        split.verify(raw,y,axis,mode)
        expected[axis] = y
    merged = np.column_stack((expected['xyz'][:,:3],expected['rot'][:,3:]))
    both = raw.copy()
    both[120:] = split.codec.transport(raw[120:],mode)
    need(merged.tobytes()==both.tobytes(),'single-group transports did not recompose')
    expected['both'] = both
    cases = {}
    for k in ARMS:
        received,executed = (values[k+'_'+point] for point in ('decoded','applied'))
        checks = dict(expected_to_decoded=difference(expected[k],received),decoded_to_applied=difference(received,executed),
                      expected_to_applied=difference(expected[k],executed))
        cases[k] = dict(match=all(v['first'] is None for v in checks.values()),checks=checks)
    return dict(reference=None,external=dict(mode=mode,arms=cases,all_match=all(x['match'] for x in cases.values()),
                                            distinguishable_tapes=len({v.tobytes() for v in expected.values()}),
                                            physical_score=None))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest='verb',required=True)
    sub.add_parser('verify')
    p = sub.add_parser('measure')
    p.add_argument('folder',type=Path)
    p.add_argument('--mode',required=True,choices=('q127','q7'))
    a = cli.parse_args()
    try:
        result = verify() if a.verb=='verify' else measure(a.folder,a.mode)
        print(json.dumps(result,sort_keys=True,allow_nan=False))
        return 0 if result['external'] is None or result['external']['all_match'] else 1
    except (ImportError,KeyError,TypeError,ValueError,EOFError,OSError,OverflowError,IndexError):
        print('No result: check package, dependencies, mode and nine independent local records.',file=sys.stderr)
        return 2


if __name__=='__main__':
    sys.exit(main())
