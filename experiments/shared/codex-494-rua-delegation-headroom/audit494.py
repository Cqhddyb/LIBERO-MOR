"""Independent recount with episode sets; membership, not aggregate SR, defines the contrast."""

def verify(a,b,summary):
    def need(ok):
        if not ok:
            raise ValueError('inconsistent opportunity table')
    ids = set(range(len(a)))
    def arms(rows):
        keep = {i for i,(k,_) in enumerate(rows) if k}
        edit = {i for i,(_,p) in enumerate(rows) if p}
        return keep,edit,{'neither':ids-(keep|edit),'continue_only':keep-edit,'patch_only':edit-keep,'both':edit&keep}
    u,v,first = arms(a)
    k,p,last = arms(b)
    fixed = (k-(v-u))|(p&(v-u))
    need(summary['matrix']=={s:{t:len(x&y) for t,y in last.items()} for s,x in first.items()})
    need(summary['support_changed']==len((k^u)|(p^v)))
    need(summary['lost_using_old_choice']==len((u|v)-fixed))
    need(summary['lost_but_recoverable']==len(((u|v)-fixed)&(p|k)))
    need(summary['became_impossible']==len((u|v)-(p|k)))
    need(summary['newly_possible']==len((p|k)-(u|v)))
    for name,which in [('continue_only_strategy',k),('always_patch',p),('original_best_fixed',fixed),('achievable',p|k)]:
        left,right = [{i//2 for i in which if i%2==parity} for parity in (0,1)]
        need(summary[name]==dict(passed=len(which),passed_both_doses=len(left&right),by_loss=[len(left),len(right)]))
