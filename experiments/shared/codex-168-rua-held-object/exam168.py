"""Use the same single-response session, with verified inputs from both workspaces."""
import panel168 as panel
from panel168 import encode, need, sha, skill, tree
from exam164 import endpoint, MODELS, MenuSession, gate
import card164

PIN='fea4e5405da10b4385fa35d8799defb1b268280029049938f232fff179c50342'


class HeldSession(MenuSession):
    def images(self,archive):
        return panel.images(archive)


session=HeldSession(panel,PIN)
seal=session.seal
dispatch=session.dispatch


def pilots(docs):
    pin=session.pilots(docs)
    before,_=card164.load()
    for model in MODELS:
        need(gate(model,before[model]['gate'])==gate(model,docs[model]['gate']),'different synthetic endpoint')
    return pin


def build(pilot,rest):
    pilots(pilot)
    return session.build(pilot,rest)
