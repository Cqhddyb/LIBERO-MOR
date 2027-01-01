"""Verify separate 403, 412, 404 and 417 subsets and compare their original 419 commitments."""
import argparse
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
TRACE = SHARED/'codex-419-rua-cross-judgment'
sys.path[:0] = [str(HERE.parents[2]/'scripts'),str(SHARED/'codex-417-rua-surface-transfer')]
import vla_diag_rua_report as report
import transfer417 as transfer
from vla_diag_pair_host import canonical,digest,need,read,save

REF = '2515e3525b87ebd30d54f81fa7f21c62c7e997b4596ff28800f6cece77f08083'
SHIFT = '58c0f4bb07eb339863507e1770cc2139b097f8bd03500c33b0a3ae53d0289fd5'


def compact(card,old):
    axis, = old['axes'].values()
    need(card['actor']==old['actor'] and card['panel']==old['panel'] and
         all(card['goal'][k]==axis[k] for k in card['goal']) and
         [{k:r[k] for k in ('pin','seal','native')} for r in card['batches']]==old['sources'],
         'not the same verified actor, data or verdicts')
    need(sum(not r['strict'] for r in card['rows'])==axis['other_only']+axis['absent'],'wrong conclusions')
    return dict(card=digest(card),source=card['source'],summary=card['summary'],
                criteria=card['criterion_breakdown'],by_surface={s:report.process.summarize(
                    [r for r in card['rows'] if r['surface']==s]) for s in card['by_surface']})


def audit(archive):
    ref = read(TRACE/'reports.json')
    need(digest(ref)==REF and read(TRACE/'release.json')==dict(transfer=SHIFT,results=REF),'original release drift')
    cat = report.rua.catalog('pairs',archive)
    out = {}
    for name in ('contacts','pairs'):
        stem,pin,seal = report.rua.EXAMPLES[name]
        batch = report.read_batch(SHARED/(stem+'.json'),pin,SHARED/(stem+'.json.gz'),seal)
        catalog = cat if name=='pairs' else report.rua.catalog('contacts')
        card = report.assemble(catalog,[batch],explain=True)
        need(card['source']=='transport_fixture','unexpected policy')
        out[name+'_probe'] = compact(card,ref[name+'_probe'])
    jobs = transfer.design(cat)
    need(canonical(jobs[0])==canonical(read(transfer.HERE/'design.json')),'transfer changed')
    earlier = transfer.old.plans(cat)
    parts = [transfer.check(cat,jobs,p) for p in transfer.PHASES]
    need(digest(transfer.surf.combine(parts))==SHIFT,'417 drift')
    for group in ('study','held_surfaces'):
        packs = []
        for i,key in enumerate(transfer.PHASES):
            same = group=='study'
            root = transfer.OLD if same else transfer.HERE
            plan = earlier[key]['hybrid'] if same else jobs[1][key]
            ev = json.loads(gzip.decompress((root/(key+'.json.gz')).read_bytes()))
            orig = ref[group]['sources'][i]
            packs.append((plan,orig['pin'],ev['hybrid'] if same else ev,orig['seal']))
        out[group] = compact(report.assemble(cat,packs,explain=True),ref[group])
    return out


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--pairs-zip',type=Path)
    cli.add_argument('--out',type=Path)
    args = cli.parse_args()
    out = audit(args.pairs_zip)
    if args.out:
        save(args.out,out)
    else:
        need(out==read(HERE/'inspection.json'),'changed criterion summary')
    for name,entry in out.items():
        print(name,canonical(entry['criteria']))
    print('Source breakdown SHA-256:',digest(out))
