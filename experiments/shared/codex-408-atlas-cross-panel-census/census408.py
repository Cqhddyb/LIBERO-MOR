"""Rebuild each frozen panel with its own reader before cross-panel normalization."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
from vla_diag_atlas_panel_census import SOURCES, raw, need, pin, census, load

PINS = {'262':'12ef33c54538b8b08001cedb36c3faef543802de58ceae0133676e50296064c8',
        '307':'a4ac9182ecde5a5638e508e0784d597acbef5f6ea5201c8a478cf27adb37708a',
        '402':'1c971ee0251940ed9b0808fcbf609be060449008877dcd3d270a55bc14e66dfb'}


def placement(row,items,side=None):
    rel = []
    for verb,mover,receiver in sorted(row['predicates']):
        suffix = '_1_contain_region' if verb=='in' else '_1'
        need(mover.endswith('_1') and receiver.endswith(suffix), 'unexpected object ID')
        rel.append([verb,mover[:-2],receiver[:-len(suffix)]])
    native = side is None
    need(row['semantic_id']==pin(sorted(row['predicates'])), 'changed predicate set')
    return dict(source='262' if native else '307',axis='placement' if native else 'sorting',
                start=row['start_id'],surface=row['arena'],physical=row['physical_sha256'],seed=row['seed'],
                items=sorted(items),relations=rel,request=row['request_id'],side=side,
                models=sorted(row['complete']) if native else [])


def native():
    sys.path.insert(0,str(HERE.parent/'codex-262-atlas-placement-inventory'))
    import inventory262 as source
    card, rows = source.build()
    need(card==json.loads((source.HERE/'card.json').read_bytes()) and pin(rows)==card['ledger']==PINS['262'],
         'placement ledger mismatch')
    for r in rows:
        if r['complete']:
            need(not r['camera_excluded'],'camera exclusion included')
            yield placement(r,r['objects'])


def sorting():
    import vla_diag_atlas_sorting_kit as source
    frozen = json.loads((source.KIT/'release.json').read_bytes())
    card, files, roster = source.build(frozen['summary']['inputs']['cameras'],'full')
    need(card==frozen['summary'] and sha256(files['index.json']).hexdigest()==frozen['index_sha256']['full']==PINS['307'],
         'sorting kit mismatch')
    for i,r in enumerate(roster.values()):
        t = r['task']
        yield placement(t,source.tables.SCENES[t['scene_id']].objects,i%2)


def alignment():
    sys.path.insert(0,str(HERE.parent/'codex-402-atlas-instruction-pairs'))
    import bundle402 as source
    payload,cat,info = source.payload()
    anchor = json.loads((source.HERE/'archive.json').read_bytes())
    need(info=={k:v for k,v in anchor.items() if k!='synthetic_check'} and
         sha256(payload).hexdigest()==PINS['402'], 'paired kit mismatch')
    for s in cat['starts']:
        for side,rid in enumerate(s['requests']):
            meta,text = source.pairs.TASKS[s['code']].generate(s['index'],side)
            prefix,sep,_ = text.partition('  (:language ')
            need(sep and meta['request']==rid and meta['semantic']==s['meanings'][side], 'request drift')
            *goals,ref = meta['semantic']
            yield dict(source='402',axis=s['axis'],start=s['id'],surface=s['room'],
                       physical=sha256(prefix.encode()).hexdigest(),seed=s['seed'],items=sorted(s['items']),
                       relations=[['align_depth',g,ref] for g in goals],request=rid,side=side,models=[])


def build():
    rows = []
    for source in SOURCES:
        result = subprocess.check_output([sys.executable,'-B','-I','-S',str(Path(__file__).resolve()),
                                          '--source',source],cwd=ROOT)
        part = json.loads(result)
        need(part and all(r['source']==source for r in part), 'wrong source')
        print('verified',source,len(part),pin(part),flush=True)
        rows.extend(part)
    book = dict(sources=PINS,rows=sorted(rows,key=lambda r:r['request']))
    return book,dict(ledger=pin(book),sources=PINS,**census(book['rows']))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--source',choices=SOURCES,help=argparse.SUPPRESS)
    cli.add_argument('--publish',action='store_true')
    args = cli.parse_args()
    if args.source:
        readers = dict(zip(SOURCES,(native,sorting,alignment),strict=True))
        sys.stdout.buffer.write(raw(list(readers[args.source]())))
    else:
        book,card = build()
        if args.publish:
            with (HERE/'panels.json.gz').open('xb') as out:
                out.write(gzip.compress(raw(book)+b'\n',mtime=0))
            with (HERE/'card.json').open('xb') as out:
                out.write(raw(card)+b'\n')
        need(load()==(book,card), 'published summary differs from upstream evidence')
        print(pin(card),raw(card['union']).decode('ascii'))
