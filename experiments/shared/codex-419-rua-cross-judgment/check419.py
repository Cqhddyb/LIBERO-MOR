"""Re-judge existing native trajectories. Never import policies, instantiate physics, or grant actions."""
import argparse
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]/'scripts'),str(HERE.parent/'codex-417-rua-surface-transfer')]
import vla_diag_rua_cross_judge as x
from vla_diag_rua_cross_judge import app,canonical,digest,need,read,save
import transfer417 as study
from transfer417 import old


def transport(cat,kind):
    prefix,pin,seal = app.EXAMPLES[kind]
    p = read(app.SHARED/(prefix+'.json'))
    ev = app.contacts.ref.read(app.SHARED/(prefix+'.json.gz'))
    return x.combine([x.verified(cat,kind,p,pin,ev,seal)])


def original(cat):
    schedule = old.plans(cat)
    reports = []
    for phase in old.PHASES:
        old.check(cat,schedule,phase)
        p = schedule[phase]['hybrid']
        ev = json.loads(gzip.decompress((study.OLD/(phase+'.json.gz')).read_bytes()))['hybrid']
        reports.append(x.verified(cat,'pairs',p,digest(p),ev,digest(ev)))
    return x.combine(reports)


def shifted(cat,expected):
    need(study.h.valid(expected), 'require a separately held, complete transfer digest')
    jobs = study.design(cat)
    need(canonical(jobs[0])==canonical(read(study.HERE/'design.json')),'wrong assignment')
    parts,reports = [],[]
    for phase in study.PHASES:
        parts.append(study.check(cat,jobs,phase))
        p = jobs[1][phase]
        ev = json.loads(gzip.decompress((study.HERE/(phase+'.json.gz')).read_bytes()))
        reports.append(x.verified(cat,'pairs',p,digest(p),ev,digest(ev)))
    merged = study.surf.combine(parts)
    need(digest(merged)==expected,'wrong 417 aggregate')
    report = x.combine(reports)
    ax = report['axes']['reference']
    native = merged['card']['overall']
    need(ax['strict']==native['strict'] and ax['off_target']==native['opposite'] and
         ax['requests']==native['requests']==96 and ax['all_strict']==native['both'], 'cross-read disagreement')
    return report


def collect(archive,expected):
    cat = app.catalog('pairs',archive)
    reports = dict(contacts_probe=transport(app.catalog('contacts'),'contacts'),
                   pairs_probe=transport(cat,'pairs'),study=original(cat))
    if expected is not None:
        reports['held_surfaces'] = shifted(cat,expected)
        need(reports['study']['actor']==reports['held_surfaces']['actor'],'different actor')
    return reports


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--pairs-zip',type=Path)
    commands = cli.add_mutually_exclusive_group(required=True)
    commands.add_argument('--older-only',action='store_true')
    commands.add_argument('--build',metavar='FULL_TRANSFER_DIGEST')
    commands.add_argument('--check',action='store_true')
    opt = cli.parse_args()
    expected = read(HERE/'release.json')['transfer'] if opt.check else opt.build
    reports = collect(opt.pairs_zip,expected)
    if opt.build:
        save(HERE/'reports.json',reports)
        save(HERE/'release.json',dict(transfer=expected,results=digest(reports)))
    if opt.check:
        need(expected is not None and canonical(read(HERE/'reports.json'))==canonical(reports) and
             read(HERE/'release.json')['results']==digest(reports),'changed aggregation')
    print(digest(reports),canonical({k:x.summary(v) for k,v in reports.items()}))
