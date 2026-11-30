"""TPC-H's 22 queries over the TPC's dbgen data, made once per scale factor
with its checksum and loaded alike into every system. The plan's driver
picks how the queries run.

  native    the suite's own runner. Each run is its own unit, a warm-up
            pass and one timed pass of the standard texts (queries/, or a
            system's own dialect) in one persistent session, with its own
            server start. Q11's FRACTION is 0.0001 / SF.
  hammerdb  HammerDB's TPROC-H driver, with HammerDB's schema, keys and
            indexes, and one virtual user. Each run is its own unit, a
            warm-up set and one timed set with its own server start. Each
            set's parameters come from a seed the plan gives, so every
            system runs the same parameters set by set, which a check unit
            proves. This path runs without TPC-H's row limits (the
            ROWNUM, LIMIT or FETCH FIRST of Q2, Q3, Q10, Q18 and Q21).
            HammerDB's upstream drivers have none, and the fork's own
            driver drops its limits to match, so all return every row.
            After a scale factor's timed units, the check
            pass runs each driver's texts once with TPC-H's validation
            parameters.

The plots compare the rows of every system with the base system's.

Parameters (the plan's [params])
  scale_factors, runs
  seed_base   hammerdb only. Set N of run R seeds with seed_base + 100 * R
              (+ 50 for the warm-up) + N
"""

DRIVERS = ['native', 'hammerdb']
DEFAULTS = dict(driver='native', scale_factors=[100], runs=3)
DRIVER_DEFAULTS = {'hammerdb': dict(scale_factors=[10, 30], seed_base=1)}
KIND = 'olap'

# Every report of this benchmark says what its results are (fair use).
NOTICE = ('The results derive from the TPC-H specification. They are not audited and are not comparable '
          'with published TPC-H results.')


def tools(p):
    return ['HAMMERDB', 'TCLSH'] if p['driver'] == 'hammerdb' else ['TCLSH']


def units(p, systems, caps):
    hdb = p['driver'] == 'hammerdb'
    b = 'benchmarks/tpch/' + p['driver'] + '/'
    out = []
    for sf in p['scale_factors']:
        ds = ('hdbh%d' if hdb else 'tpch%d') % sf
        out.append(dict(name='gen sf%d' % sf, system=None, kind='prep', dataset=ds, cap=caps.get('prep', 7200),
                        argv=['benchmarks/tpch/gen.sh', str(sf)]))
        out += [dict(name='load %s %s' % (s, ds), system=s, kind='load', dataset=ds, cap=caps.get('load', 14400),
                     argv=[b + 'load.sh', str(sf)]) for s in systems]
        # The systems take turns, so a slow drift of the machine falls on all.
        for r in range(1, p['runs'] + 1):
            argv = [b + 'unit.sh', str(sf), str(r)] + ([str(p['seed_base'])] if hdb else [])
            out += [dict(name='%s sf%d run%d' % (s, sf, r), system=s, kind='unit', dataset=ds, cap=caps.get('unit', 7200),
                         argv=argv) for s in systems]
        if hdb:
            out.append(dict(name='same parameters sf%d' % sf, system=None, kind='check', dataset=ds, cap=600,
                            argv=[b + 'same-params.sh', str(sf)]))
            out += [dict(name='%s sf%d check' % (s, sf), system=s, kind='check', dataset=ds, cap=caps.get('check', 3600),
                         argv=[b + 'check.sh', str(sf)]) for s in systems]
    return out


def plots(p):
    by = ', HammerDB TPROC-H driver' if p['driver'] == 'hammerdb' else ''
    return [dict(kind='olap', case='sf%d' % sf, name='sf%d' % sf, desc='TPC-H SF%d%s' % (sf, by), expected='benchmarks/tpch/expected.txt')
            for sf in p['scale_factors']]
