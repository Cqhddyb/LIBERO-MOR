"""Rejoin authenticated public subcards. A joined score is not one historical live session."""
from functools import lru_cache
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parents[2]/'scripts'),str(HERE.parent/'codex-141-rua-joint-interface'),
              str(HERE.parent/'codex-166-rua-single-label')]
import vla_diag_rua_process as process
from vla_diag_rua_process import encode, joint, need, sha, tree
import check141
import card166
import example167

FIXTURE='a54d53b37167bb1f99732ee20ac948cc5e990acd2079d525dbfff9340d4504c7'


def fixture():
    original=joint.panel(lambda k,t,r:example167.decide(t,None,None))[0]
    def menu(session):
        doc=process.menus.control('abstain',session)
        doc['answers']={k:example167.decide(t,None,None) for k,t in session.panel.frozen()[1].items()}
        return doc
    result=process.score(original,*(menu(v) for v in process.PANELS.values()))
    need(sha(encode(result)+b'\n')==FIXTURE,'different from the recorded external fixture')
    return result


@lru_cache(None)
def build():
    process.preflight()
    single=card166.check()
    mixed=card166.card164.check()
    results={}
    for model in card166.x.MODELS:
        choices,_,_=check141.source(model)
        original=dict(schema=joint.VERSION,roster=joint.ROSTER,answers=choices)
        doc=process.score(original,*card166.submissions(model))
        need(doc['original']==check141.check(model),'original feedback card drift')
        for menu,source in [('mixed',mixed),('single',single)]:
            need(all(source['results'][model][k]==v for k,v in doc['menus'][menu].items()),'menu drift')
        need(doc['menus']['mixed_to_single']==single['results'][model]['mixed_to_single'],'interface drift')
        results[model]=doc
    return dict(version=process.VERSION,fixture=FIXTURE,models=results)


def checked():
    report=build()
    need(encode(report)+b'\n'==tree.skill.raw(HERE/'card.json'),'archived join changed')
    fixture()
    return report


def display(report):
    for model,data in report['models'].items():
        print('167 |',model,'| distinct archived inputs',data['unique_packets'])
        process.display(data)


if __name__=='__main__':
    if sys.argv[1:]==['--export']:
        fixture()
        tree.save(HERE/'card.json',build())
    display(checked())
