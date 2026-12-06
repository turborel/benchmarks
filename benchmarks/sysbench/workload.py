"""The sysbench OLTP benchmark: its parameters, its units in order, and
its plots. The runner loads this file and calls these functions; nothing
here names a system.

Parameters (the plan's [params])
  tables, rows     the dataset, rows per table
  workloads        sysbench's Lua workloads
  threads          client thread counts of each unit's steps
  seconds, warmup  each step's timed seconds, and the warm-up's
  runs             units of each workload for each system
"""

DEFAULTS = dict(tables=8, rows=10000000, threads=[1, 16, 64, 256], seconds=90, warmup=60, runs=3,
                workloads=['oltp_point_select', 'oltp_read_only', 'oltp_read_write', 'oltp_write_only', 'oltp_insert',
                           'oltp_update_index', 'oltp_update_non_index', 'oltp_delete'])
TOOLS = ['SYSBENCH']
KIND = 'oltp'


def rows_text(n):
    for d, u in ((10**6, 'M'), (10**3, 'k')):
        if n >= d:
            return '%g%s' % (n / d, u)
    return str(n)


def desc(p):
    return '%s rows x %d tables' % (rows_text(p['rows']), p['tables'])


def checkpoint_period(p):
    """Seconds between checkpoints, half a timed window."""
    return p['seconds'] // 2


def window_text(p):
    return 'A timed window is %d s per thread step, and the suite\'s period is half of it, %d s.' % (p['seconds'], checkpoint_period(p))


def units(p, systems, caps):
    ds = 'sb%dx%d' % (p['tables'], p['rows'])
    b = 'benchmarks/sysbench/'
    out = [dict(name='load %s %s' % (s, ds), system=s, kind='load', dataset=ds, cap=caps.get('load', 7200),
                argv=[b + 'load.sh', str(p['tables']), str(p['rows'])]) for s in systems]
    cap = caps.get('unit', max(1500, p['warmup'] + len(p['threads']) * p['seconds'] + 1080))
    thr = ' '.join(str(t) for t in p['threads'])
    for r in range(1, p['runs'] + 1):
        for wl in p['workloads']:
            for s in systems:
                out.append(dict(name='%s %s run%d' % (s, wl, r), system=s, kind='unit', dataset=ds, cap=cap,
                                argv=[b + 'unit.sh', str(p['tables']), str(p['rows']), wl, thr, str(p['seconds']), str(p['warmup']), str(r)]))
    return out


def plots(p):
    return [dict(kind='sysbench', case='', name='sysbench', desc=desc(p), step=10 if p['seconds'] >= 60 else 1)]
