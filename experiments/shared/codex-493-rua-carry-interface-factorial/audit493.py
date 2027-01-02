"""Check effects with request sets, including offsetting wins/losses at identical scores."""


def independent(rows,summary):
    def need(ok):
        if not ok:
            raise ValueError('incorrect paired recount')
    order = ['native','q255','mean','mean_q255']
    need(summary['order'] == order)
    universe = {(r['start'],r['role']) for r in rows}
    need(len(universe) == len(rows) == summary['n'])
    for event,values in summary['events'].items():
        hits = [{(r['start'],r['role']) for r in rows if r[k][event]} for k in order]
        native,q,m,both = hits
        for k,h in zip(order,hits,strict=True):
            need(values['arms'][k] == dict(count=len(h),gains=len(h-native),losses=len(native-h)))
        gain = both-(native|q|m)
        loss = (native&q&m)-both
        need(values['joint_only'] == len(loss|gain) and values['joint_only_gain'] == len(gain)
             and values['joint_only_loss'] == len(loss))
        need(values['interaction_count'] == len(both-m)-len(m-both)-len(q-native)+len(native-q))
        for v in range(16):
            pattern = format(v,'04b')
            subjects = universe.copy()
            for b,h in zip(pattern,hits,strict=True):
                subjects.intersection_update(h if b == '1' else universe-h)
            need(len(subjects) == values['patterns'].get(pattern,0))
        need(sum(values['patterns'].values()) == len(universe))
