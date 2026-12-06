"""TPC-C, driven by HammerDB's TPROC-C driver, the one driver so far
(benchmarks/tpcc/hammerdb). Its parameters, units and plots.

Parameters (the plan's [params])
  cases     a list of tables, warehouses and vus, with allwarehouse = true
            to have each virtual user pick any warehouse (the case larger
            than memory)
  rampup_min, duration_min, runs

Each warehouse count is loaded once and kept as a snapshot. Its units run
next, run by run, case by case, system by system, so with drop_data the
data of one size is gone before the next is built.
"""

DRIVERS = ['hammerdb']
DEFAULTS = dict(driver='hammerdb', cases=[dict(warehouses=500, vus=64), dict(warehouses=500, vus=128),
                       dict(warehouses=2000, vus=128, allwarehouse=True)], rampup_min=3, duration_min=20, runs=3)
TOOLS = ['HAMMERDB']
KIND = 'oltp'

# Every report of this benchmark says what its results are (fair use).
NOTICE = ('The results derive from the TPC-C specification. They are not audited and are not comparable '
          'with published TPC-C results.')


def checkpoint_period(p):
    return p['duration_min'] * 60 // 2


def window_text(p):
    return 'The timed window is %d minutes, and the suite\'s period is half of it, %g minutes.' % (p['duration_min'], p['duration_min'] / 2)


def units(p, systems, caps):
    b = 'benchmarks/tpcc/' + p['driver'] + '/'
    out, seen = [], []
    for c in p['cases']:
        if c['warehouses'] not in seen:
            seen.append(c['warehouses'])
    for w in seen:
        ds = 'tpcc%d' % w
        out += [dict(name='load %s %s' % (s, ds), system=s, kind='load', dataset=ds, cap=caps.get('load', max(10800, 7 * w + 400)),
                     argv=[b + 'load.sh', str(w)]) for s in systems]
        for r in range(1, p['runs'] + 1):
            for c in p['cases']:
                if c['warehouses'] != w:
                    continue
                al = bool(c.get('allwarehouse'))
                cap = caps.get('unit', (p['rampup_min'] + p['duration_min']) * 60 + (2220 if al else 1620))
                for s in systems:
                    out.append(dict(name='%s w%d v%d run%d' % (s, w, c['vus'], r), system=s, kind='unit', dataset=ds, cap=cap,
                                    argv=[b + 'unit.sh', str(w), str(c['vus']), str(p['rampup_min']), str(p['duration_min']), str(r),
                                          'true' if al else 'false']))
    return out


def plots(p):
    return [dict(kind='tpcc', case='', name='tpcc', desc='')]
