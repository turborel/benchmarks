"""ClickBench's 43 queries over its hits table. Each run is its own unit,
a warm-up pass and one timed pass in one persistent session, with its own
server start. The download is checked against deps.toml's row count and
SHA-256 before anything is loaded.

Parameters (the plan's [params])
  rows    0 for the full table, or only the first rows (to try the suite)
  runs
"""

DEFAULTS = dict(rows=0, runs=3)
TOOLS = ['TCLSH']
KIND = 'olap'


def units(p, systems, caps):
    b = 'benchmarks/clickbench/'
    rows = str(p['rows'])
    ds = 'cb' + ('' if p['rows'] == 0 else rows)
    out = [dict(name='get hits %s' % ('full' if p['rows'] == 0 else rows), system=None, kind='prep', dataset=ds,
                cap=caps.get('prep', 3600), argv=[b + 'get.sh', rows])]
    out += [dict(name='load %s %s' % (s, ds), system=s, kind='load', dataset=ds, cap=caps.get('load', 7200),
                 argv=[b + 'load.sh', rows]) for s in systems]
    for r in range(1, p['runs'] + 1):
        out += [dict(name='%s %s run%d' % (s, ds, r), system=s, kind='unit', dataset=ds, cap=caps.get('unit', 3600),
                     argv=[b + 'unit.sh', rows, str(r)]) for s in systems]
    return out


def plots(p):
    case = 'full' if p['rows'] == 0 else 'rows%d' % p['rows']
    desc = 'ClickBench' if p['rows'] == 0 else 'ClickBench, first %s rows' % ('%gM' % (p['rows'] / 1e6) if p['rows'] >= 10**6 else p['rows'])
    return [dict(kind='olap', case=case, name=case, desc=desc, expected='benchmarks/clickbench/expected.txt')]
