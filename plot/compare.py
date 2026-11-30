#!/usr/bin/env python3
"""Compare each query's rows between two systems, and exit 1 on any
difference the expected file does not list for that pair.

    compare.py DIR_A DIR_B --names A B [--queries QUERY_DIR] [--expected FILE]

A and B are the systems' names, as the run calls them. Every directory
named rows under DIR_A (runN/rows, or check/rows) is paired with the one
at the same place under DIR_B, and each file NAME.p1 in it (CSV, the rows
of the first timed pass) with its namesake. A client.log beside a rows
directory gives each query's pass 1 status. A query that failed or timed
out on either side, or on both, is a difference, and so is a file one
side lacks.

Values are compared exactly, with these rules.
  Integers (digits only) must be equal.
  Other numbers are equal when rounding or truncating the more precise one
  to the digits the other printed gives the other. The SQL standard leaves
  it to the implementation whether an inexact result such as an AVG is
  rounded or truncated (ISO/IEC 9075-2:2023, 4.5.2), and the systems differ.
  0.1235 matches 0.124, 0.123 and 0.12350, not 0.122.
  Text must be equal after trailing spaces are dropped, since a CHAR(n)
  value comes back padded to n and the standard compares such values as
  if the shorter were padded with spaces under a PAD SPACE collation
  (ISO/IEC 9075-2:2023, 4.3.2). The two spellings of NULL (an empty field
  and \\N) are one value, and so are a timestamp with a zero fraction and
  the same timestamp without one. A timestamp at midnight is the date it
  falls on, since some schemas keep the TPC-H dates in TIMESTAMP columns
  where others have DATE (HammerDB's schemas differ so by system).
Rows are compared in order. When the same rows come back in another order,
the reorder is allowed only where the query's ORDER BY leaves the order
open, that is among rows with equal sort keys or when there is no ORDER BY.
With a LIMIT, rows tied at the cut may differ, and so may rows tied at
the start of an OFFSET window; a LIMIT with no ORDER BY at all may return
any rows of the right count. The sort keys are found in
NAME.sql of the queries directory beside the rows directory (the texts
the run used), or else of QUERY_DIR. A reorder that cannot be judged, for
want of the query text or of a sort key among the output columns, counts
as a difference.

Differences the systems are expected to show are listed in the expected
file, one "SYSTEM SYSTEM QUERY REASON" a line, for that pair of systems in
either order. They are reported, not failed.
"""
import argparse, csv, os, re, sys
from decimal import Decimal, InvalidOperation, ROUND_DOWN, ROUND_HALF_EVEN, ROUND_HALF_UP

ap = argparse.ArgumentParser(usage='compare.py DIR_A DIR_B --names A B [--queries QUERY_DIR] [--expected FILE]')
ap.add_argument('dir_a')
ap.add_argument('dir_b')
ap.add_argument('--names', nargs=2, required=True)
ap.add_argument('--queries')
ap.add_argument('--expected')
A = ap.parse_args()
tdir, odir = A.dir_a, A.dir_b
qarg = qdir = A.queries
tname, oname = A.names
expected = {}
if A.expected:
    if not os.path.exists(A.expected):
        sys.exit('compare.py: no expected file %s' % A.expected)
    with open(A.expected) as f:
        for l in f:
            if l.strip() and not l.startswith('#'):
                x = l.split(None, 3)
                if len(x) < 4:
                    sys.exit('compare.py: %s has a line that is not SYSTEM SYSTEM QUERY REASON: %s' % (A.expected, l.strip()))
                if {x[0], x[1]} == {tname, oname}:
                    expected[x[2]] = x[3].strip()

NUM = re.compile(r'^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$')
TSZ = re.compile(r'^(\d{4}-\d\d-\d\d[ T]\d\d:\d\d:\d\d)\.0+$')
MIDNIGHT = re.compile(r'^(\d{4}-\d\d-\d\d)[ T]00:00:00$')


def norm_text(x):
    if x == '\\N':
        return ''
    return MIDNIGHT.sub(r'\1', TSZ.sub(r'\1', x.rstrip(' ')))


def same(x, y):
    if x == y:
        return True
    if NUM.match(x) and NUM.match(y):
        if re.match(r'^[+-]?\d+$', x) and re.match(r'^[+-]?\d+$', y):
            return int(x) == int(y)
        try:
            a, b = Decimal(x), Decimal(y)
        except InvalidOperation:
            return False
        if a.as_tuple().exponent < b.as_tuple().exponent:
            a, b = b, a
        # a is the less precise side; b rounded to its digits, either way of
        # breaking a tie, or truncated to them, must give a.
        q = Decimal(1).scaleb(a.as_tuple().exponent)
        return a in (b.quantize(q, ROUND_HALF_EVEN), b.quantize(q, ROUND_HALF_UP), b.quantize(q, ROUND_DOWN))
    return norm_text(x) == norm_text(y)


def row_same(r, s):
    return len(r) == len(s) and all(same(a, b) for a, b in zip(r, s))


def sort_key(r):
    out = []
    for c in r:
        if NUM.match(c):
            out.append((0, float(c), ''))
        else:
            out.append((1, 0.0, norm_text(c)))
    return out


def read_rows(p):
    with open(p, newline='', encoding='utf-8', errors='replace') as f:
        return [r for r in csv.reader(f)]


def statuses(rowsdir):
    """Pass 1 status of each query, from a client.log beside the rows directory."""
    p = os.path.join(os.path.dirname(rowsdir), 'client.log')
    out = {}
    if os.path.exists(p):
        with open(p, errors='replace') as f:
            for l in f:
                x = l.split()
                if len(x) == 6 and x[0] == 'Q' and x[2] == 'pass' and x[3] == '1':
                    out[x[1]] = 'ok' if NUM.match(x[4]) else x[4]
    return out


# --- the sort keys of a query ---------------------------------------------

def tokens(sql):
    """Words and symbols at their parenthesis depth, comments and strings kept whole."""
    sql = re.sub(r'--[^\n]*', ' ', sql)
    sql = re.sub(r'/\*.*?\*/', ' ', sql, flags=re.S)
    out, depth = [], 0
    for m in re.finditer(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"|`[^`]*`|\w+|[^\s\w]", sql):
        t = m.group(0)
        if t == ')':
            depth -= 1
        out.append((t, depth))
        if t == '(':
            depth += 1
    return out


def split_commas(ts):
    parts, cur = [], []
    for t, dpt in ts:
        if t == ',' and dpt == ts[0][1]:
            parts.append(cur)
            cur = []
        else:
            cur.append((t, dpt))
    parts.append(cur)
    return [p for p in parts if p]


def text(ts):
    return ''.join(t.strip('"`').lower() for t, _ in ts)


def last_query(ts):
    """The tokens of a text's last query, as a text of several statements
    (a view made, read and dropped) returns the rows of that one."""
    parts, cur = [], []
    for t in ts:
        if t[0] == ';' and t[1] == 0:
            parts.append(cur)
            cur = []
        else:
            cur.append(t)
    parts.append(cur)
    qs = [p for p in parts if p and p[0][0].upper() in ('SELECT', 'WITH', 'VALUES', '(')]
    return qs[-1] if qs else ts


def order_info(sql):
    """(sort keys as output column indexes or None, has ORDER BY, has LIMIT, unmapped key text)."""
    ts = last_query(tokens(sql))
    up = [(t.upper(), dp) for t, dp in ts]
    top = [i for i, (t, dp) in enumerate(up) if dp == 0]
    limit = any(t in ('LIMIT', 'FETCH', 'TOP') for t, dp in up if dp == 0)
    ob = [i for i in top if up[i][0] == 'ORDER' and i + 1 < len(up) and up[i + 1][0] == 'BY']
    if not ob:
        return [], False, limit, None
    start = ob[-1] + 2
    stop = next((i for i in top if i >= start and up[i][0] in ('LIMIT', 'FETCH', 'OFFSET', 'SETTINGS', 'FORMAT', 'UNION')), len(ts))
    keys = split_commas(ts[start:stop])
    sel = next((i for i in top if up[i][0] == 'SELECT'), None)
    frm = next((i for i in top if sel is not None and i > sel and up[i][0] == 'FROM'), len(ts))
    items = split_commas([x for x in ts[sel + 1:frm] if x[0].upper() not in ('DISTINCT',)]) if sel is not None else []
    names = []
    for it in items:
        alias = None
        if len(it) >= 2 and it[-2][0].upper() == 'AS':
            alias, expr = it[-1][0].strip('"`').lower(), it[:-2]
        elif len(it) >= 2 and re.match(r'^\w+$', it[-1][0]) and re.match(r'^[\w"`]', it[-2][0]) and it[-2][0] not in ('.',) \
                and it[-2][0].upper() not in ('CASE', 'END', 'NOT', 'AND', 'OR', 'IS', 'NULL'):
            alias, expr = it[-1][0].strip('"`').lower(), it[:-1]
        else:
            expr = it
        e = text(expr)
        names.append((alias, e, e.split('.')[-1]))
    out = []
    for k in keys:
        k = [x for x in k if x[0].upper() not in ('ASC', 'DESC', 'NULLS', 'FIRST', 'LAST')]
        kt = text(k)
        if re.match(r'^\d+$', kt):
            out.append(int(kt) - 1)
            continue
        hit = next((i for i, (a, e, tail) in enumerate(names) if kt in (a, e) or kt.split('.')[-1] in (a, tail) and '(' not in kt), None)
        if hit is None:
            return None, True, limit, kt
        out.append(hit)
    return out, True, limit, None


def q_limit(name):
    """Whether the query cuts its rows with a LIMIT, either after ordering
    them or with no ORDER BY at all, when any rows of the right count are
    a right answer."""
    p = os.path.join(qdir or '', name + '.sql')
    if not qdir or not os.path.exists(p):
        return False
    with open(p, encoding='utf-8') as f:
        keys, ordered, limit, _ = order_info(f.read())
    return limit and (not ordered or bool(keys))


def q_offset(name):
    """Whether the query skips rows with OFFSET, so rows tied at the start
    of its window may differ too."""
    p = os.path.join(qdir or '', name + '.sql')
    if not qdir or not os.path.exists(p):
        return False
    with open(p, encoding='utf-8') as f:
        return re.search(r'\bOFFSET\b', f.read(), re.I) is not None


def judge_reorder(name, a, b):
    """None if the reorder is allowed, else why not."""
    if not qdir or not os.path.exists(os.path.join(qdir, name + '.sql')):
        return 'no query text to tell whether the order is fixed'
    with open(os.path.join(qdir, name + '.sql'), encoding='utf-8') as f:
        keys, ordered, limit, bad = order_info(f.read())
    if keys is None:
        return 'ORDER BY key %s is not an output column, so the order cannot be checked' % bad
    if any(k >= min(len(r) for r in a + b) for k in keys):
        return 'an ORDER BY ordinal is past the last column'
    if not ordered:
        return None
    # The sort keys must come in the same sequence on both sides; rows may
    # differ only inside a run of equal keys, and in the last run under LIMIT
    # (and the first, under OFFSET).
    ka, kb = [[r[k] for k in keys] for r in a], [[r[k] for k in keys] for r in b]
    for i, (x, y) in enumerate(zip(ka, kb)):
        if not row_same(x, y):
            return 'row %d is out of the ORDER BY order (sort keys %s and %s)' % (i + 1, x, y)
    i = 0
    while i < len(a):
        j = i
        while j + 1 < len(a) and row_same(ka[j + 1], ka[i]):
            j += 1
        ga, gb = sorted(a[i:j + 1], key=sort_key), sorted(b[i:j + 1], key=sort_key)
        cut = limit and (j == len(a) - 1 or (i == 0 and q_offset(name)))
        if not all(row_same(r, s) for r, s in zip(ga, gb)) and not cut:
            return 'rows %d to %d share their sort keys but differ' % (i + 1, j + 1)
        i = j + 1
    return None


# --- the comparison -------------------------------------------------------

pairs = []
for root, dirs, _ in os.walk(tdir):
    if os.path.basename(root) == 'rows':
        pairs.append(os.path.relpath(root, tdir))
pairs.sort()
bad = exp = reord = badreord = 0
if not pairs:
    print('no rows directories under %s' % tdir)
    bad += 1
for rel in pairs:
    ta, ob = os.path.join(tdir, rel), os.path.join(odir, rel)
    # The query texts the run used sit beside its rows; else QUERY_DIR.
    qdir = os.path.join(os.path.dirname(ta), 'queries') if os.path.isdir(os.path.join(os.path.dirname(ta), 'queries')) else qarg
    print('== %s: %s against %s' % (rel, tname, oname))
    if not os.path.isdir(ob):
        print('%s has no %s' % (oname, rel))
        bad += 1
        continue
    sa, sb = statuses(ta), statuses(ob)
    names = sorted({f[:-3] for f in os.listdir(ta) + os.listdir(ob) if f.endswith('.p1')} | set(sa) | set(sb))
    for q in names:
        why, reorder = None, False
        st_a, st_b = sa.get(q, 'ok'), sb.get(q, 'ok')
        pa, pb = os.path.join(ta, q + '.p1'), os.path.join(ob, q + '.p1')
        if st_a != 'ok' or st_b != 'ok':
            why = 'pass 1 %s on %s, %s on %s' % (st_a, tname, st_b, oname)
        elif not os.path.exists(pa) or not os.path.exists(pb):
            why = 'no rows file on %s' % (tname if not os.path.exists(pa) else oname)
        else:
            a, b = read_rows(pa), read_rows(pb)
            if len(a) != len(b):
                why = '%d rows on %s, %d on %s' % (len(a), tname, len(b), oname)
            else:
                diff = [i for i, (r, s) in enumerate(zip(a, b)) if not row_same(r, s)]
                if diff:
                    i = diff[0]
                    why = '%d of %d rows differ, first row %d: %s %s, %s %s' % (len(diff), len(a), i + 1, tname, a[i], oname, b[i])
                    multiset = all(row_same(r, s) for r, s in zip(sorted(a, key=sort_key), sorted(b, key=sort_key)))
                    j = judge_reorder(q, a, b)
                    if j is None and (multiset or q_limit(q)):
                        print('%s same rows in an order the query leaves open%s' % (q, '' if multiset else ', rows tied at the LIMIT or OFFSET, or cut by a LIMIT with no ORDER BY, differ'))
                        reord += 1
                        continue
                    if multiset:
                        reorder = True
                        why = 'the same rows in another order: ' + (j or 'the query has no ORDER BY but the rows differ under LIMIT')
                    elif j:
                        why += '; ' + j
        if why is None:
            print('%s same%s' % (q, ', though the expected file lists it' if q in expected else ''))
        elif q in expected:
            print('%s differs, as expected: %s. (%s)' % (q, expected[q], why))
            exp += 1
        else:
            print('%s DIFFERS: %s' % (q, why))
            bad += 1
            badreord += reorder
print('unexpected differences: %d, of them reorders the ORDER BY does not allow: %d; expected differences: %d; allowed reorders: %d'
      % (bad, badreord, exp, reord))
sys.exit(1 if bad else 0)
