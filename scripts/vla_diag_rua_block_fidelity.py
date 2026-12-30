"""Factor motion transport by delegation. All task comparisons hold B's destination fixed."""
from collections import Counter

if __package__:
    from . import vla_diag_rua_tabletop_controls as op
else:
    import vla_diag_rua_tabletop_controls as op

need = op.need
ORDER = ('00','10','01','11')  # A, B; 1 quantizes a block. The prefix is never changed.
MODES = ('q127','q7')


def paired(series):
    """Count cancellations, conditional effects and interactions on the same actual tasks."""
    need(all(len(row)==4 and all(type(x) is bool for x in row) for row in series),'nonbinary factorial')
    def diff(i,j):
        gain = sum(not r[i] and r[j] for r in series)
        loss = sum(r[i] and not r[j] for r in series)
        return dict(gain=gain,loss=loss,net=gain-loss)
    counts = {k:sum(row[i] for row in series) for i,k in enumerate(ORDER)}
    effects = {k:diff(i,j) for k,i,j in [('A',0,1),('B',0,2),('AB',0,3),('A_given_B',2,3),('B_given_A',1,3)]}
    interaction = effects['A_given_B']['net']-effects['A']['net']
    need(interaction==effects['B_given_A']['net']-effects['B']['net'],'interaction mismatch')
    patterns = Counter(''.join(str(int(x)) for x in row) for row in series)
    return dict(n=len(series),passed=counts,rates={k:v/len(series) if series else None for k,v in counts.items()},
                patterns=dict(sorted(patterns.items())),effects=effects,interaction_count=interaction)


def compare(grids):
    """One 2x2 per precision. Input: four complete, matched, independently judged physical grids."""
    need(set(grids)==set(ORDER),'expected 00, 10, 01, 11')
    reference = grids['00']
    cells = {}
    for code in ORDER:
        grid = grids[code]
        need(set(grid)==set(reference),'changed roster')
        op.summarize(grid)  # validates both axes and every arm
        cells[code] = {k:op.paths(k[2],k[1],v) for k,v in grid.items()}
    starts = {k:cells['00'][k]['start'] for k in reference}
    need(all(starts[k]==c[k]['start'] for c in cells.values() for k in reference),'initial placement changed')
    resolved = [k for k in starts if starts[k] in op.STARTS[:2]]
    def row(k,action,metric):
        # Requested B, never selected from outcomes. Swapping the first delivery swaps which B arm to read.
        arm = (('keep','regrasp_a') if k[1]==k[2] else ('reroute_b','both'))[action]
        return tuple(grids[code][k][arm][metric] for code in ORDER)
    def switches(axis,m):
        fixed = 1 if axis=='fixed_goal' else 2
        groups = sorted({(k[0],k[fixed]) for k in starts})
        pairs = [[k for k in starts if (k[0],k[fixed])==g] for g in groups]
        def label(code,pair):
            return op.category([cells[code][k] for k in pair],m)
        labels = [[label(code,p) for code in ORDER] for p in pairs]
        return dict(required=paired([tuple(v=='must_switch' for v in r) for r in labels]),
                    changes={c:dict(Counter(r[0]+' -> '+r[i] for r in labels)) for i,c in enumerate(ORDER[1:],1)})
    def metric(m):
        return dict(correct_then_wait_wrong_then_retry=paired([row(k,starts[k]=='wrong_bin',m) for k in resolved]),
                    by_start={s:paired([row(k,s=='wrong_bin',m) for k in resolved if starts[k]==s])
                              for s in op.STARTS[:2]},
                    wait=paired([row(k,False,m) for k in starts]),retry=paired([row(k,True,m) for k in starts]),
                    **{axis:switches(axis,m) for axis in ('fixed_goal','fixed_observation')})
    return dict(order=list(ORDER),positions=len(starts),unresolved=len(starts)-len(resolved),
                starts=dict(Counter(starts.values())),outcomes={m:metric(m) for m in op.METRICS})


def transmit(u,mode,code):
    """Only this entry point requires NumPy. Return the transmitted tape and per-block residuals."""
    if __package__:
        from . import vla_diag_rua_command_codec as codec
    else:
        import vla_diag_rua_command_codec as codec
    np = codec.np
    need(mode in MODES and code in ORDER and isinstance(u,np.ndarray) and u.shape==(840,7) and
         u.dtype==np.dtype('<f4'),'expected a 3 x 280 tick continuous control')
    sent = codec.transport(u,'f32')
    evidence = []
    for k,flag in enumerate(code,1):
        part = slice(280*k,280*(k+1))
        wire = mode if flag=='1' else 'f32'
        sent[part] = codec.transport(u[part],wire)
        evidence.append(codec.residual(u[part],sent[part],wire))
    need(sent[:280].tobytes()==u[:280].tobytes() and sent[:,6].tobytes()==u[:,6].tobytes(),
         'unexpected prefix or gripper change')
    return sent,evidence
