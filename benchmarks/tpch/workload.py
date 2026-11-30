"""TPC-H's 22 queries, run natively. Each run is its own unit, a warm-up
pass and one timed pass in one persistent session, with its own server
start. The data comes from the TPC's dbgen, made once per scale factor.
A system with no dialect of its own runs queries/standard. Q11's FRACTION
is 0.0001 / SF.

Parameters (the plan's [params])
  scale_factors, runs
"""

DEFAULTS = dict(scale_factors=[100], runs=3)
TOOLS = ['TCLSH']
KIND = 'olap'


def units(p, systems, caps):
    b = 'benchmarks/tpch/'
    out = []
    for sf in p['scale_factors']:
        ds = 'tpch%d' % sf
        out.append(dict(name='gen sf%d' % sf, system=None, kind='prep', dataset=ds, cap=caps.get('prep', 7200), argv=[b + 'gen.sh', str(sf)]))
        out += [dict(name='load %s %s' % (s, ds), system=s, kind='load', dataset=ds, cap=caps.get('load', 14400),
                     argv=[b + 'load.sh', str(sf)]) for s in systems]
        # The systems take turns, so a slow drift of the machine falls on all.
        for r in range(1, p['runs'] + 1):
            out += [dict(name='%s sf%d run%d' % (s, sf, r), system=s, kind='unit', dataset=ds, cap=caps.get('unit', 7200),
                         argv=[b + 'unit.sh', str(sf), str(r)]) for s in systems]
    return out


def plots(p):
    return [dict(kind='olap', case='sf%d' % sf, name='sf%d' % sf, desc='TPC-H SF%d' % sf) for sf in p['scale_factors']]
