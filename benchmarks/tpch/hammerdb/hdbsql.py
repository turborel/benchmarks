#!/usr/bin/env python3
"""The query texts of a HammerDB TPROC-H driver, read from the pinned fork.

Each driver keeps its 22 texts in its set_query proc, one "set sql(N)"
line each, with placeholders :1, :2 and so on that its sub_query fills
with random values. The timed sets run those texts, so the check pass and
the parameter record read them from the same file, and the suite keeps no
copy of them.

    hdbsql.py check DRIVER_TCL SF OUT_DIR
        Write OUT_DIR/qNN.sql, each text with TPC-H's validation parameters
        (TPC-H 3.0.1, the third clause of each query's 2.4.N), Q11's
        FRACTION 0.0001 / SF in the driver's own format. Q15 is the
        driver's three statements, the view made, read and dropped.
    hdbsql.py params DRIVER_TCL LOG OUT_JSON
        Match each text of a set's log (HAMMERDB_QUERY_LOG, "-- seed S" and
        "-- qN" headers) against the driver's templates and write the seed
        and each query's parameters. A text that matches no template fails.
    hdbsql.py split LOG OUT_DIR
        Write each text of a set's log to OUT_DIR/qNN.sql, as the set ran it,
        for the untimed rows pass after the set.
    hdbsql.py same RAW SF
        Fail unless every system's sets of scale factor SF drew the same
        parameters, set by set (RAW/SYSTEM/sfSF/runR/SET/params.json).
    hdbsql.py columns SCHEMA_SQL TABLE
        The awk fields that reorder a dbgen .tbl row of TABLE into the
        column order the schema's CREATE TABLE gives.
"""
import glob
import json
import os
import re
import sys

# The validation parameters of TPC-H 3.0.1, by query and by the driver's
# placeholder number (its sub_query fills them in this order).
VALIDATION = {
    1: ['90'],
    2: ['15', 'BRASS', 'EUROPE'],
    3: ['BUILDING', '1995-03-15'],
    4: ['1993-07-01'],
    5: ['ASIA', '1994-01-01'],
    6: ['1994-01-01', '0.06', '24'],
    7: ['FRANCE', 'GERMANY'],
    8: ['BRAZIL', 'AMERICA', 'ECONOMY ANODIZED STEEL'],
    9: ['green'],
    10: ['1993-10-01'],
    11: ['GERMANY', None],
    12: ['MAIL', 'SHIP', '1994-01-01'],
    13: ['special', 'requests'],
    14: ['1995-09-01'],
    15: ['1996-01-01'],
    16: ['Brand#45', 'MEDIUM POLISHED', '49', '14', '23', '45', '19', '3', '36', '9'],
    17: ['Brand#23', 'MED BOX'],
    18: ['300'],
    19: ['Brand#12', 'Brand#23', 'Brand#34', '1', '10', '20'],
    20: ['forest', '1994-01-01', 'CANADA'],
    21: ['SAUDI ARABIA'],
    22: ['13', '31', '23', '29', '30', '18', '17'],
}

# The column order of dbgen's .tbl files (TPC-H 3.0.1, 1.4.1).
TBL = {
    'region': 'r_regionkey r_name r_comment',
    'nation': 'n_nationkey n_name n_regionkey n_comment',
    'supplier': 's_suppkey s_name s_address s_nationkey s_phone s_acctbal s_comment',
    'customer': 'c_custkey c_name c_address c_nationkey c_phone c_acctbal c_mktsegment c_comment',
    'part': 'p_partkey p_name p_mfgr p_brand p_type p_size p_container p_retailprice p_comment',
    'partsupp': 'ps_partkey ps_suppkey ps_availqty ps_supplycost ps_comment',
    'orders': 'o_orderkey o_custkey o_orderstatus o_totalprice o_orderdate o_orderpriority o_clerk o_shippriority o_comment',
    'lineitem': 'l_orderkey l_partkey l_suppkey l_linenumber l_quantity l_extendedprice l_discount l_tax l_returnflag '
                'l_linestatus l_shipdate l_commitdate l_receiptdate l_shipinstruct l_shipmode l_comment',
}

# The view name of Q15 carries the virtual user's position; the check pass
# runs as the first user.
POSITION = '1'


def tcl_string(s):
    """The value of a Tcl word in double quotes or braces."""
    if s.startswith('{'):
        return s[1:-1]
    s = s[1:-1]
    return re.sub(r'\\(.)', r'\1', s).replace('$myposition', '\0')


def templates(path):
    with open(path, encoding='utf-8') as f:
        src = f.read()
    m = re.search(r'^proc set_query \{ myposition \} \{\n(.*?)^\}', src, re.S | re.M)
    if not m:
        sys.exit('hdbsql.py: no set_query proc in %s' % path)
    out = {}
    for l in m.group(1).splitlines():
        x = re.match(r'\s*set sql\((\d+)\) ("(?:[^"\\]|\\.)*"|\{.*\})\s*$', l)
        if x:
            out[int(x.group(1))] = tcl_string(x.group(2))
    if sorted(out) != list(range(1, 23)):
        sys.exit('hdbsql.py: %s has texts %s, not the 22 queries' % (path, sorted(out)))
    return out


def fill(t, vals):
    # :10 before :1, so a longer number is never cut.
    return re.sub(r':(\d+)', lambda m: vals[int(m.group(1)) - 1] if 0 < int(m.group(1)) <= len(vals) else m.group(0), t)


def check(src, sf, out):
    os.makedirs(out, exist_ok=True)
    fraction = '%11.10f' % (0.0001 / float(sf))
    for n, t in templates(src).items():
        vals = [fraction if v is None else v for v in VALIDATION[n]]
        sql = fill(t, vals).replace('\0', POSITION)
        if re.search(r':\d', re.sub(r"'[^']*'", '', sql)):
            sys.exit('hdbsql.py: q%02d keeps a placeholder: %s' % (n, sql))
        with open(os.path.join(out, 'q%02d.sql' % n), 'w', encoding='utf-8') as f:
            f.write(sql.strip().rstrip(';') + '\n')


def pattern(t):
    out, seen = [], set()
    for part in re.split(r'(:\d+|\0)', t):
        if part == '\0':
            out.append(r'\d+')
        elif re.match(r':\d+$', part):
            k = 'p' + part[1:]
            out.append('(?P=%s)' % k if k in seen else '(?P<%s>.*?)' % k)
            seen.add(k)
        else:
            out.append(re.escape(' '.join(part.split())) if part.strip() else r'\s*')
    return re.compile(r'\s*'.join(x for x in out if x) + r'\s*;?\s*$', re.S)


def params(src, log, out):
    ts = {n: pattern(' '.join(t.split())) for n, t in templates(src).items()}
    with open(log, encoding='utf-8') as f:
        text = f.read()
    seed = re.search(r'^-- seed (\S+)', text, re.M)
    parts = re.split(r'^-- q(\d+)\s*$', text, flags=re.M)
    got = {}
    for i in range(1, len(parts), 2):
        n, sql = int(parts[i]), ' '.join(parts[i + 1].split())
        m = ts[n].match(sql) if n in ts else None
        if not m:
            sys.exit('hdbsql.py: q%d of %s matches no template of %s' % (n, log, src))
        got['q%02d' % n] = [v for _, v in sorted(m.groupdict().items(), key=lambda kv: int(kv[0][1:]))]
    if len(got) != 22:
        sys.exit('hdbsql.py: %s holds %d queries, not 22' % (log, len(got)))
    with open(out, 'w') as f:
        json.dump(dict(seed=seed.group(1) if seed else None, params=got), f, indent=1, sort_keys=True)


def split(log, out):
    with open(log, encoding='utf-8') as f:
        parts = re.split(r'^-- q(\d+)\s*$', f.read(), flags=re.M)
    n = 0
    for i in range(1, len(parts), 2):
        with open(os.path.join(out, 'q%02d.sql' % int(parts[i])), 'w', encoding='utf-8') as f:
            f.write(parts[i + 1].strip() + '\n')
        n += 1
    if n != 22:
        sys.exit('hdbsql.py: %s holds %d queries, not 22' % (log, n))


def same(raw, sf):
    sets = {}
    for p in glob.glob(os.path.join(raw, '*', 'sf%s' % sf, 'run*', '*', 'params.json')):
        rel = os.path.relpath(p, raw).split(os.sep)
        sets.setdefault(tuple(rel[2:4]), {})[rel[0]] = json.load(open(p))
    if not sets:
        sys.exit('hdbsql.py: no params.json under %s for sf%s' % (raw, sf))
    systems = {s for v in sets.values() for s in v}
    bad = 0
    for k in sorted(sets):
        v = sets[k]
        if set(v) != systems:
            print('%s/%s: only %s have it' % (k[0], k[1], ', '.join(sorted(v))))
            bad += 1
            continue
        first = sorted(v)[0]
        for s in sorted(v):
            if v[s] != v[first]:
                q = [x for x in v[first]['params'] if v[first]['params'][x] != v[s]['params'].get(x)]
                print('%s/%s: %s and %s drew other parameters (seed %s and %s; %s)' % (
                    k[0], k[1], first, s, v[first]['seed'], v[s]['seed'], ', '.join(q) or 'seed'))
                bad += 1
    print('sf%s: %d sets of %s compared, %d differ' % (sf, len(sets), ', '.join(sorted(systems)), bad))
    sys.exit(1 if bad else 0)


def columns(schema, table):
    with open(schema, encoding='utf-8') as f:
        s = f.read()
    m = re.search(r'CREATE TABLE\s+%s\s*\((.*?)\)\s*;' % table, s, re.I | re.S)
    if not m:
        sys.exit('hdbsql.py: no CREATE TABLE %s in %s' % (table, schema))
    cols = []
    depth, cur = 0, ''
    for c in m.group(1) + ',':
        if c == '(':
            depth += 1
        elif c == ')':
            depth -= 1
        if c == ',' and depth == 0:
            w = cur.split()[0].lower()
            if w not in ('constraint', 'primary', 'foreign', 'unique', 'check'):
                cols.append(w)
            cur = ''
        else:
            cur += c
    order = TBL[table.lower()].split()
    if sorted(cols) != sorted(order):
        sys.exit('hdbsql.py: %s in %s has columns %s, not those of the .tbl file' % (table, schema, cols))
    print(','.join('$%d' % (order.index(c) + 1) for c in cols))


if __name__ == '__main__':
    a = sys.argv[1:]
    cmds = {'check': (check, 3), 'params': (params, 3), 'split': (split, 2), 'same': (same, 2), 'columns': (columns, 2)}
    if not a or a[0] not in cmds or len(a) - 1 != cmds[a[0]][1]:
        sys.exit(__doc__)
    cmds[a[0]][0](*a[1:])
