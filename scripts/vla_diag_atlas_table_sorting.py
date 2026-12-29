"""Two-bin sorting on four established Atlas tables, not four new room meshes."""
from dataclasses import dataclass
from itertools import combinations

if __package__:
    from . import vla_diag_atlas as base
    from . import vla_diag_atlas_two_bins as low
else:
    import vla_diag_atlas as base
    import vla_diag_atlas_two_bins as low

VERSION = 'atlas-table-sorting-v1'


@dataclass(frozen=True)
class TableSorting(base.Scene):
    @property
    def id(self):
        return '--'.join(('two-bins',self.arena,self.a,self.b))

    @property
    def objects(self):
        return (self.a,self.b,*low.BINS,base.BYSTANDER)

    def start(self,i):
        if type(i) is not int or i!=0:
            raise ValueError('one paired layout per tabletop graph')
        key = f'{VERSION}--{self.id}--s0'
        return dict(start_id=key,init=0,seed=900_000_000+int(base.sha(key)[:7],16),
                    slots_mm={k:list(xy) for k,xy in zip(self.objects,low.XY,strict=True)})

    def physical(self,i):
        # Keep the native tabletop sampler and fixture for each room. Replace the
        # one legacy containment declaration with both, always in the same order.
        text = super().physical(i)
        def declaration(dest):
            return f'    (contain_region (:target {dest}_1))\n'
        orig = declaration(base.ARENAS[self.arena][3])
        if text.count(orig)!=1:
            raise ValueError('unexpected tabletop BDDL')
        return text.replace(orig,''.join(map(declaration,low.BINS)))

    def compile(self,i,goal):
        if goal not in low.BRANCHES:
            raise ValueError('two opposing assignments only')
        row,text = super().compile(i,goal)
        return dict(row,schema=VERSION,destinations=dict(zip('pr',low.BINS,strict=True))),text


SCENES = {s.id:s for arena in base.ARENAS for a,b in combinations(base.TARGETS,2)
          for s in [TableSorting(arena,a,b)]}
