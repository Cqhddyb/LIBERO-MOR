"""Reciprocal depth alignment under a third, target-capable, nearby distractor.

Public compiler only. The fixed physical judge is the original depth-alignment
judge. Never give the metadata, BDDL, geometry or masks to a policy.
"""
if __package__:
    from . import vla_diag_atlas_depth_alignment as base
else:
    import vla_diag_atlas_depth_alignment as base

VERSION = 'atlas-distractor-alignment-v1'
TICKS, WALL_NS, score, need, atlas = base.TICKS, base.WALL_NS, base.score, base.need, base.atlas
# Recover only template *definitions*, never old resets, trajectories, or labels.
LAYOUTS = tuple(i for offset in (0,72) for i in range(offset+8,offset+16))


def generate(index,role):
    need(type(index) is int and 0<=index<len(LAYOUTS),'unknown layout')
    meta,source = base.generate(LAYOUTS[index],role)
    old = atlas.BYSTANDER
    new = 'cream_cheese' if index%8<4 else 'butter'
    need(meta['items'][-1]==old and new not in meta['items'],'duplicate distractor')
    meta['items'][2] = new
    zones = meta['zones_mm']
    x,y,w = zones.pop('slot_'+old)
    need((x,y)==(145,0),'different parent layout')
    def rect(at):
        return ' '.join(str(v/1000) for v in (at-w,y-w,at+w,y+w))
    need(source.count(rect(x))==1,'ambiguous distractor region')
    text = source.replace(old,new).replace(rect(x),rect(55))
    zones['slot_'+new] = [55,0,w]
    meta.update(index=index,seed=373000+index,graph='--'.join([meta['room'],*meta['items']]),bddl=atlas.sha(text))
    del meta['request']
    meta['request'] = atlas.sha(atlas.canonical([VERSION,meta,20,TICKS,WALL_NS]))
    return meta,text
