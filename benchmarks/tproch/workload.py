"""HammerDB's TPROC-H, its implementation of TPC-H's 22 queries, with one
virtual user. Every system loads the same rows, dbgen's files made once
per scale factor, into HammerDB's schema with HammerDB's own statements.
Each run is its own unit, a warm-up set and one timed set with its own
server start, each set's parameters drawn from a seed the plan gives, so
every system runs the same parameters set by set, which a check unit
proves. Both drivers return every row of each query, as neither carries
TPC-H's row limits. After a scale factor's timed units, the check pass
runs each driver's texts once with TPC-H's validation parameters, and the
plots compare their rows.

Parameters (the plan's [params])
  scale_factors, runs
  seed_base   set N of a run seeds with seed_base + 100 * RUN (+ 50 for
              the warm-up) + N
"""

DEFAULTS = dict(scale_factors=[10, 30], runs=3, seed_base=1)
TOOLS = ['HAMMERDB', 'TCLSH']
KIND = 'olap'


def units(p, systems, caps):
    b = 'benchmarks/tproch/'
    out = []
    for sf in p['scale_factors']:
        ds = 'hdbh%d' % sf
        out.append(dict(name='gen sf%d' % sf, system=None, kind='prep', dataset=ds, cap=caps.get('prep', 7200),
                        argv=['benchmarks/tpch/gen.sh', str(sf)]))
        out += [dict(name='load %s %s' % (s, ds), system=s, kind='load', dataset=ds, cap=caps.get('load', 14400),
                     argv=[b + 'load.sh', str(sf)]) for s in systems]
        for r in range(1, p['runs'] + 1):
            out += [dict(name='%s sf%d run%d' % (s, sf, r), system=s, kind='unit', dataset=ds, cap=caps.get('unit', 7200),
                         argv=[b + 'unit.sh', str(sf), str(r), str(p['seed_base'])]) for s in systems]
        out.append(dict(name='same parameters sf%d' % sf, system=None, kind='check', dataset=ds, cap=600,
                        argv=[b + 'same-params.sh', str(sf)]))
        out += [dict(name='%s sf%d check' % (s, sf), system=s, kind='check', dataset=ds, cap=caps.get('check', 3600),
                     argv=[b + 'check.sh', str(sf)]) for s in systems]
    return out


def plots(p):
    return [dict(kind='olap', case='sf%d' % sf, name='sf%d' % sf, desc='TPROC-H SF%d' % sf) for sf in p['scale_factors']]
