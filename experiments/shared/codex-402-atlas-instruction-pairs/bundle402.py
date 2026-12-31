"""Rebuild the catalog from independently closed physical qualification artifacts."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PACKAGES = ['codex-367-atlas-depth-alignment', 'codex-373-atlas-distractor-alignment',
            'codex-389-atlas-ordered-alignment','codex-400-atlas-reference-clearance']
sys.path[:0] = [str(HERE),str(ROOT/'scripts'),*(str(HERE.parent/p) for p in PACKAGES)]
import pairs
from pairs import canonical, digest, need, read, save
import tail367 as first
import read373 as second
import read389 as order
import read400 as wide

PINS = {'367':'c179f302c7e4ae44d5e049c7e2cd313c4e64202c48335aeff9c81f47a56087d7',
        '373':'7a1630340ecae639880c2546168690a5292de3d3b000bf990df7442d285bcbf3',
        '389':'eaf853234d9ca4809e0bdcc5c424547356783b6dc7ae6044e61bf58ae802b413',
        '400':'74332457656038d9c57e8b262a7029afeda6f18b13ba34d4d9827623a5d7101e'}


def inputs(full):
    a = first.verify()
    records = first.originals()+first.read(first.HERE/'tail-11-95.json.gz')
    need(digest(records)==a['ledger'], 'old stopped segment missing')
    b_rows,b = second.all_docs()
    c_rows,c = order.collect()
    pins = dict(PINS)
    if full:
        pins['400'] = '233d50e2a10be973c2cc127788172101e881dd696870f616f5df6989d55d7572'
        d_rows,d = wide.collect()
        final_source = d
    else:
        final_source = wide.verify('pilot')
        d_rows,d = final_source['records'],final_source['summary']
    need(list(map(digest,(a,b,c,final_source))) == list(pins.values()), 'wrong closed sources')
    return pins, [('367',records,a['paired_ids']),('373',b_rows,b['eligible']),('389',c_rows,c['eligible']),
                  ('400',d_rows,d['eligible'])]


def sources(full=False):
    pins,panels = inputs(full)
    starts,examples = [],[]
    diagnostics = {}
    for code,docs,eligible in panels:
        accepted = [d for d in docs if d['index'] in eligible]
        need(eligible and [d['index'] for d in accepted] == sorted(set(eligible)), 'incomplete or duplicate source')
        for d in accepted:
            screen,other = d['screens']
            need(canonical(screen) == canonical(other), 'unmatched initial observations')
            s = pairs.make(code,d['index'],screen)
            signals = []
            for j in (0,1):
                r = d['arms'][j]
                m = r['motion']
                need(r['replayed'] == digest(m) and m['start'] == digest(screen['start']) and
                     m['sim_us'] == s['ticks']*50000 and r['key']==m['key'], 'wrong replay or start')
                job,text = pairs.TASKS[code].generate(s['index'],j)
                need(job['bddl']==pairs.sha(text) and job['seed']==s['seed'], 'BDDL drift')
                own,reverse = pairs.judge(s,j,m['signals'])
                need(own['strict'] and not reverse['strict'], 'unqualified record')
                signals.append(m['signals'])
            if d is accepted[0]:
                examples.append(dict(id=s['id'],signals=signals))
            starts.append(s)
        diagnostics[code] = dict(designs=len(docs), admitted=len(accepted), not_admitted=len(docs)-len(accepted))
    cat = dict(version=pairs.VERSION,scope='full' if full else 'pilot-only-400',sources=pins,
               qualification=diagnostics,example=digest(examples),starts=starts,inventory=pairs.inventory(starts))
    return pairs.validate(cat),examples


def payload():
    cat,examples = sources(True)
    files = {'catalog.json':(canonical(cat)+'\n').encode('ascii'),
             'example.json':(canonical(examples)+'\n').encode('ascii')}
    for p in [HERE/'pairs.py',HERE/'portable.md',*(ROOT/'scripts'/('vla_diag_atlas'+k+'.py')
              for k in ('','_slide','_depth_alignment','_distractor_alignment','_ordered_alignment',
                        '_reference_choice','_reference_clearance'))]:
        need(p.resolve(strict=True)==p,'indirect source')
        files['README.md' if p.suffix=='.md' else p.name] = p.read_bytes().replace(b'\r\n',b'\n')
    buf = BytesIO()
    with ZipFile(buf,'w') as out:
        for name,data in sorted(files.items()):
            entry = ZipInfo(name)
            entry.create_system,entry.external_attr = 3,0o100644 << 16
            out.writestr(entry,data)
    raw = buf.getvalue()
    return raw,cat,dict(archive_sha256=sha256(raw).hexdigest(),catalog_sha256=sha256(files['catalog.json']).hexdigest(),
                        size=len(raw),files=len(files),inventory=cat['inventory'],qualification=cat['qualification'])


def smoke(raw,cat,meta):
    # Only freshly generated local bytes, never user-supplied ZIP contents.
    with TemporaryDirectory() as folder, ZipFile(BytesIO(raw)) as z:
        root = Path(folder)
        need(z.testzip() is None and len(z.namelist())==11 and all(Path(n).name == n for n in z.namelist()),
             'unexpected members')
        z.extractall(root)
        def call(*args):
            p = subprocess.run([sys.executable,'-B','-I','-S','pairs.py','--pin',meta['catalog_sha256'],*args],
                               cwd=root,capture_output=True,timeout=90)
            need(p.returncode==0,p.stderr[-800:])
            return json.loads(p.stdout)
        need(call('list')['inventory']==cat['inventory'] and len(call('example'))==4, 'demo disagreement')
        need(call('export','generated')==cat['inventory'],'unexpected export')
        actor = digest('kit self-test only')
        demo = read(root/'example.json')
        ids = [d['id'] for d in demo]
        args = [x for i in ids for x in ('--pair',i)]
        reg = call(*args,'register',actor)
        need(reg['registration']==pairs.registration(cat,actor,ids), 'registration changed')
        records = []
        for j in reg['registration']['jobs']:
            src = root/'generated'/j['pair']
            s = read(src/'binding.json')
            signals = demo[ids.index(j['pair'])]['signals'][j['side']]
            records.append(pairs.record(j,screen=s['screen'],signals=signals,sim_us=s['ticks']*50000,
                                        wall_ns=1230000000,wait_ns=43000000))
        ledger = dict(registration=reg['registration'],records=records)
        save(root/'dry.json',ledger)
        report = call(*args,'score','dry.json','--actor',actor,'--commitment',reg['commitment'],'--seal',digest(ledger))
        need(report['subset'] and not report['certified'] and sum(r['both'] for r in report['axes'].values())==4,
             'synthetic smoke failed')
        for s in cat['starts']:
            folder = root/'generated'/s['id']
            need(read(folder/'binding.json') == s, 'corrupt binding')
            for j in (0,1):
                job,_ = pairs.TASKS[s['code']].generate(s['index'],j)
                need(sha256((folder/f'{j}.bddl').read_bytes()).hexdigest() == s['bddl'][j] and
                     (folder/f'{j}.txt').read_bytes() == (job['instruction']+'\n').encode(), 'bad export')
        return digest(report)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--dev',action='store_true')
    mode.add_argument('--build',type=Path)
    mode.add_argument('--verify',type=Path)
    a = cli.parse_args()
    if a.dev:
        doc,_ = sources()
        print(doc['scope'],digest(doc),'closed controls checked')
    else:
        raw,cat,meta = payload()
        meta['synthetic_check'] = smoke(raw,cat,meta)
        if (HERE/'archive.json').is_file():
            need(canonical(meta)==canonical(read(HERE/'archive.json')), 'changed publication manifest')
        if a.build:
            with a.build.open('xb') as dst:
                dst.write(raw)
        else:
            need(a.verify.read_bytes()==raw,'archive drift')
        print(canonical(meta))
