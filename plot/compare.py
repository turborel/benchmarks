#!/usr/bin/env python3
"""Compare each query's rows between two systems, and exit 1 on any
difference the expected file does not allow for that pair.

    compare.py DIR_A DIR_B --names A B [--queries QUERY_DIR] [--expected FILE] [--case CASE]

A and B are the systems' names, as the run calls them. Every directory
named rows under DIR_A or DIR_B (runN/rows, or check/rows) is paired with
the one at the same place under the other, and a directory one side lacks
is a difference. Each file NAME.p1 in it (CSV, the rows of the first timed
pass) is paired with its namesake. A client.log beside a rows directory
gives each query's pass 1 status. A query that failed or timed out on
either side, or on both, is a difference, and so is a rows file one side
lacks or both lack. Every query of the texts beside the rows counts, so a
query with no rows and no status on either side is a difference too. No
rows directory at all is a difference.

Values are compared exactly, with these rules.
  Integers (digits only) must be equal. An integer against a number with
  a nonzero fraction is a difference, so 3 is not 3.7.
  Other numbers are equal when rounding or truncating the more precise one
  to the digits the other printed gives the other. The SQL standard leaves
  it to the implementation whether an inexact result such as an AVG is
  rounded or truncated (ISO/IEC 9075-2:2023, 4.5.2), and the systems differ.
  0.1235 matches 0.124, 0.123 and 0.12350, not 0.122. A number in E
  notation, or one whose last printed digit is left of the point, must
  carry at least 6 significant digits for that, so 1.5e10 is not
  15999999999 while 1.50000e10 is 15000001234.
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
Where a LIMIT really cut the rows, as the query returned as many rows as
the LIMIT asks for, the rows tied at the cut may differ, and a LIMIT with
no ORDER BY at all may return any rows of that count. Rows tied at the
start of a window with an OFFSET above 0 may differ too. A LIMIT that
returned fewer rows cut nothing, and then every row must match. The sort
keys and the LIMIT are found in NAME.sql of the queries directory beside
the rows directory (the texts the run used), or else of QUERY_DIR. A
reorder that cannot be judged, for want of the query text or of a sort
key among the output columns, counts as a difference.

Differences the systems are expected to show are listed in the expected
file, each with a scope that says how far the rows may differ, for that
pair of systems in either order and for one case or every case. The
expected file itself describes its lines. An entry never covers a failed
query or a missing rows file. The case is CASE, or else the first part of
CASE/runN/rows under each system's directory, or else the name of the
directory given.
"""
import argparse, csv, os, re, sys
from decimal import Decimal, InvalidOperation, ROUND_DOWN, ROUND_HALF_EVEN, ROUND_HALF_UP

ap = argparse.ArgumentParser(usage='compare.py DIR_A DIR_B --names A B [--queries QUERY_DIR] [--expected FILE] [--case CASE]')
ap.add_argument('dir_a')
ap.add_argument('dir_b')
ap.add_argument('--names', nargs=2, required=True)
ap.add_argument('--queries')
ap.add_argument('--expected')
ap.add_argument('--case')
A = ap.parse_args()
tdir, odir = A.dir_a, A.dir_b
qarg = qdir = A.queries
tname, oname = A.names


def parse_expected(path):
    """The entries of an expected file for this pair, by (query, case)."""
    out = {}
    with open(path) as f:
        for n, l in enumerate(f, 1):
            if not l.strip() or l.startswith('#'):
                continue
            x = l.split()
            where = '%s line %d' % (path, n)
            if len(x) < 6 or x[4] not in ('multiset', 'value', 'rows'):
                sys.exit('compare.py: %s is not SYSTEM SYSTEM QUERY CASE SCOPE ... REASON with a scope of multiset, value or rows' % where)
            sys_a, sys_b, q, case, scope = x[:5]
            e = dict(scope=scope)
            if scope == 'multiset':
                rest = x[5:]
            elif scope == 'value':
                m = re.match(r'^(\d+),(\d+)$', x[5]) if len(x) > 8 else None
                pins = dict(v.split('=', 1) for v in x[6:8] if '=' in v)
                if not m or set(pins) != {sys_a, sys_b} or case == '*':
                    sys.exit('compare.py: %s is not SYSTEM SYSTEM QUERY CASE value ROW,COLUMN SYSTEM=VALUE SYSTEM=VALUE REASON for one case' % where)
                e.update(cell=(int(m.group(1)), int(m.group(2))), values=pins)
                rest = x[8:]
            else:
                if len(x) < 8 or not x[5].isdigit() or case == '*':
                    sys.exit('compare.py: %s is not SYSTEM SYSTEM QUERY CASE rows COLUMN KEY[|KEY...] REASON for one case' % where)
                e.update(column=int(x[5]), keys=x[6].split('|'))
                rest = x[7:]
            if not rest:
                sys.exit('compare.py: %s gives no reason' % where)
            e['reason'] = ' '.join(rest)
            if {sys_a, sys_b} == {tname, oname}:
                out[(q, case)] = e
    return out


expected = {}
if A.expected:
    if not os.path.exists(A.expected):
        sys.exit('compare.py: no expected file %s' % A.expected)
    expected = parse_expected(A.expected)

NUM = re.compile(r'^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$')
TSZ = re.compile(r'^(\d{4}-\d\d-\d\d[ T]\d\d:\d\d:\d\d)\.0+$')
MIDNIGHT = re.compile(r'^(\d{4}-\d\d-\d\d)[ T]00:00:00$')
# The fewest significant digits a number in E notation may agree to.
FLOAT_DIGITS = 6


def norm_text(x):
    if x == '\\N':
        return ''
    return MIDNIGHT.sub(r'\1', TSZ.sub(r'\1', x.rstrip(' ')))


INT = re.compile(r'^[+-]?\d+$')


def sig_digits(d):
    """The significant digits a number was printed with."""
    t = d.as_tuple()
    return len(t.digits) - next((i for i, x in enumerate(t.digits) if x), len(t.digits))


def same(x, y):
    if x == y:
        return True
    if NUM.match(x) and NUM.match(y):
        try:
            a, b = Decimal(x), Decimal(y)
        except InvalidOperation:
            return False
        if INT.match(x) and INT.match(y):
            return a == b
        # An integer against a number with a fraction is a difference,
        # unless the fraction is zero.
        if (INT.match(x) and b != b.to_integral_value()) or (INT.match(y) and a != a.to_integral_value()):
            return False
        if a == b:
            return True
        sa = x
        if a.as_tuple().exponent < b.as_tuple().exponent:
            a, b, sa = b, a, y
        # a, printed as sa, is the less precise side. A side printed in E
        # notation, or one whose last digit falls left of the point, must
        # carry at least FLOAT_DIGITS significant digits, so 1.5e10 is not
        # 15999999999.
        if ('e' in sa.lower() or a.as_tuple().exponent > 0) and sig_digits(a) < FLOAT_DIGITS:
            return False
        # Then b rounded to a's digits, either way of breaking a tie, or
        # truncated to them, must give a.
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


def query_text(name):
    p = os.path.join(qdir or '', name + '.sql')
    if not qdir or not os.path.exists(p):
        return None
    with open(p, encoding='utf-8') as f:
        return f.read()


def cut_of(sql):
    """(row count, offset) the query's last LIMIT, FETCH FIRST or TOP and
    OFFSET give, each None where the text has none or not as a number."""
    ts = [t.upper() for t, dp in last_query(tokens(sql)) if dp == 0]
    n = off = None
    for i, t in enumerate(ts):
        nxt = ts[i + 1] if i + 1 < len(ts) else ''
        if t in ('LIMIT', 'TOP') and nxt.isdigit():
            n = int(nxt)
            if t == 'LIMIT' and ts[i + 2:i + 3] == [','] and ts[i + 3:i + 4] and ts[i + 3].isdigit():
                off, n = n, int(ts[i + 3])
        elif t == 'FETCH' and nxt in ('FIRST', 'NEXT'):
            n = int(ts[i + 2]) if i + 2 < len(ts) and ts[i + 2].isdigit() else 1
        elif t == 'OFFSET' and nxt.isdigit():
            off = int(nxt)
    return n, off


def q_cut(name, rows):
    """Whether the query's LIMIT really cut its rows, as it returned as
    many rows as the LIMIT asks for. Under a LIMIT that returned fewer,
    every row came back and none was cut."""
    sql = query_text(name)
    if sql is None:
        return False
    n, _ = cut_of(sql)
    return n is not None and rows == n


def q_limit(name, rows):
    """Whether the query's LIMIT cut its rows, either after ordering them
    or with no ORDER BY at all, so that any rows of the right count, or
    any rows tied at the cut, are a right answer."""
    sql = query_text(name)
    if sql is None:
        return False
    keys, ordered, limit, _ = order_info(sql)
    return limit and q_cut(name, rows) and (not ordered or bool(keys))


def q_offset(name):
    """Whether the query skips rows with an OFFSET above 0, so rows tied
    at the start of its window may differ too."""
    sql = query_text(name)
    if sql is None:
        return False
    _, off = cut_of(sql)
    return bool(off)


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
        # Ties cross the cut only where the group reaches it, at the last
        # row of a LIMIT that returned all it asked for, or at the first row
        # of an OFFSET window.
        cut = limit and ((j == len(a) - 1 and q_cut(name, len(a))) or (i == 0 and q_offset(name)))
        if not all(row_same(r, s) for r, s in zip(ga, gb)) and not cut:
            return 'rows %d to %d share their sort keys but differ' % (i + 1, j + 1)
        i = j + 1
    return None


# --- the comparison -------------------------------------------------------

def judge(q, a, b):
    """Compare two systems' rows of one query, (None, note) when they agree
    under the rules above, with a note on an allowed reorder, else (why,
    whether they are the same rows in another order)."""
    if len(a) != len(b):
        return '%d rows on %s, %d on %s' % (len(a), tname, len(b), oname), False
    diff = [i for i, (r, s) in enumerate(zip(a, b)) if not row_same(r, s)]
    if not diff:
        return None, None
    i = diff[0]
    why = '%d of %d rows differ, first row %d: %s %s, %s %s' % (len(diff), len(a), i + 1, tname, a[i], oname, b[i])
    multiset = all(row_same(r, s) for r, s in zip(sorted(a, key=sort_key), sorted(b, key=sort_key)))
    j = judge_reorder(q, a, b)
    if j is None and (multiset or q_limit(q, len(a))):
        return None, 'same rows in an order the query leaves open%s' % (
            '' if multiset else ', rows tied at the LIMIT or OFFSET, or cut by a LIMIT with no ORDER BY, differ')
    if multiset:
        return 'the same rows in another order: ' + (j or 'the query has no ORDER BY but the rows differ under LIMIT'), True
    return why + ('; ' + j if j else ''), False


def multiset_same(a, b):
    return len(a) == len(b) and all(row_same(r, s) for r, s in zip(sorted(a, key=sort_key), sorted(b, key=sort_key)))


def as_expected(e, q, case, a, b):
    """Whether the rows differ only as the expected entry allows, as (True,
    note) or (False, why)."""
    if e['scope'] == 'multiset':
        if multiset_same(a, b):
            return True, 'the same %d rows, the order unchecked' % len(a)
        return False, 'the expected entry allows another order of the same rows, but the rows differ'
    if e['scope'] == 'value':
        r, c = e['cell']
        for name, rows in ((tname, a), (oname, b)):
            if len(rows) < r or len(rows[r - 1]) < c:
                return False, '%s has no row %d column %d' % (name, r, c)
            if not same(rows[r - 1][c - 1], e['values'][name]):
                return False, '%s gives %s at row %d column %d, the expected entry pins %s' % (
                    name, rows[r - 1][c - 1], r, c, e['values'][name])
        blank = lambda rows: [[x if (k + 1, n + 1) != (r, c) else '' for n, x in enumerate(row)] for k, row in enumerate(rows)]
        why, _ = judge(q, blank(a), blank(b))
        if why:
            return False, 'beside the pinned value, ' + why
        return True, 'each system gives its pinned value'
    # rows, only the named rows may differ
    col, keys = e['column'], e['keys']
    named = lambda row: len(row) >= col and any(same(row[col - 1], k) for k in keys)
    for name, rows in ((tname, a), (oname, b)):
        got = [k for k in keys if any(len(row) >= col and same(row[col - 1], k) for row in rows)]
        if len(got) != len(keys) or sum(named(row) for row in rows) != len(keys):
            return False, '%s does not return each named row once' % name
    why, _ = judge(q, [row for row in a if not named(row)], [row for row in b if not named(row)])
    if why:
        return False, 'beside the named rows, ' + why
    return True, 'only the named rows differ'


def case_of(rel):
    """The case a rows directory belongs to, CASE/runN/rows under a
    system's directory, or the system's case directory itself."""
    if A.case:
        return A.case
    parts = rel.split(os.sep)
    return parts[0] if len(parts) > 2 else os.path.basename(os.path.normpath(tdir))


def rows_dirs(d):
    return {os.path.relpath(root, d) for root, _, _ in os.walk(d) if os.path.basename(root) == 'rows'}


pairs = sorted(rows_dirs(tdir) | rows_dirs(odir))
bad = exp = reord = badreord = 0
if not pairs:
    print('no rows directories under %s or %s' % (tdir, odir))
    bad += 1
for rel in pairs:
    ta, ob = os.path.join(tdir, rel), os.path.join(odir, rel)
    # The query texts the run used sit beside its rows; else QUERY_DIR.
    qdir = os.path.join(os.path.dirname(ta), 'queries') if os.path.isdir(os.path.join(os.path.dirname(ta), 'queries')) else qarg
    case = case_of(rel)
    print('== %s: %s against %s' % (rel, tname, oname))
    missing = [n for n, d in ((tname, ta), (oname, ob)) if not os.path.isdir(d)]
    if missing:
        print('%s has no %s' % (' and '.join(missing), rel))
        bad += 1
        continue
    sa, sb = statuses(ta), statuses(ob)
    # Every query the run ran, by its rows files, its statuses and the
    # texts beside the rows, so a query with no rows on either side counts.
    texts = {f[:-4] for f in os.listdir(qdir) if re.match(r'^q\d+\.sql$', f)} if qdir and os.path.isdir(qdir) and qdir != qarg else set()
    names = sorted({f[:-3] for f in os.listdir(ta) + os.listdir(ob) if f.endswith('.p1')} | set(sa) | set(sb) | texts)
    if not names:
        print('no queries in %s on either side' % rel)
        bad += 1
    for q in names:
        why, reorder, entry = None, False, None
        st_a, st_b = sa.get(q, 'ok'), sb.get(q, 'ok')
        pa, pb = os.path.join(ta, q + '.p1'), os.path.join(ob, q + '.p1')
        if st_a != 'ok' or st_b != 'ok':
            why = 'pass 1 %s on %s, %s on %s' % (st_a, tname, st_b, oname)
        elif not os.path.exists(pa) or not os.path.exists(pb):
            why = 'no rows file on %s' % ' or '.join(n for n, p in ((tname, pa), (oname, pb)) if not os.path.exists(p))
        else:
            a, b = read_rows(pa), read_rows(pb)
            why, note = judge(q, a, b)
            if why is None and note:
                print('%s %s' % (q, note))
                reord += 1
                continue
            reorder = bool(note)
            if why is not None:
                entry = expected.get((q, case)) or expected.get((q, '*'))
                if entry is None and any(k[0] == q for k in expected):
                    why += '; the expected file lists %s, but not for case %s' % (q, case)
                elif entry is not None:
                    ok, how = as_expected(entry, q, case, a, b)
                    if ok:
                        print('%s differs, as expected: %s. (%s; %s)' % (q, entry['reason'], how, why))
                        exp += 1
                        continue
                    why += '; ' + how
        # An expected entry never covers a failed query or a missing rows file.
        if why is None:
            print('%s same%s' % (q, ', though the expected file lists it' if (q, case) in expected or (q, '*') in expected else ''))
        else:
            print('%s DIFFERS: %s' % (q, why))
            bad += 1
            badreord += reorder
print('unexpected differences: %d, of them reorders the ORDER BY does not allow: %d; expected differences: %d; allowed reorders: %d'
      % (bad, badreord, exp, reord))
sys.exit(1 if bad else 0)
