#!/usr/bin/env python3
"""Compare each query's rows between two systems, and exit 1 on any
difference the expected file does not allow for that pair.

    compare.py DIR_A DIR_B --names A B [--systems SYS_A SYS_B] [--queries QUERY_DIR] [--expected FILE] [--case CASE]

A and B are the systems' names, as the run calls them, and SYS_A and SYS_B
their adapters, which the expected file names, when a run's labels are
not the adapters' own names. Every directory
named rows under DIR_A or DIR_B (runN/rows, runN/exact/rows, check/rows or
runN/setN/rows) is paired with
the one at the same place under the other, and a directory one side lacks
is a difference. Each file NAME.p1 in it (CSV, the rows of the first timed
pass) is paired with its namesake. A client.log beside a rows directory
gives each query's pass 1 status. A query that failed or timed out on
either side, or on both, is a difference, and so is a rows file one side
lacks or both lack. Every query of the texts beside the rows counts, so a
query with no rows and no status on either side is a difference too. No
rows directory at all is a difference. The rows of a run's untimed
passes beside the timed one, runN/next/rows and runN/checks/rows, are not
paired, as the rules below read them.

Values are compared exactly, with these rules.
  Integers (digits only) must be equal. An integer against a number with
  a nonzero fraction is a difference, so 3 is not 3.7.
  Other numbers are equal when rounding or truncating the more precise one
  to the digits the other printed gives the other. The SQL standard leaves
  it to the implementation whether an inexact result such as an AVG is
  rounded or truncated (ISO/IEC 9075-2:2023, 4.5.2), and the systems differ.
  0.1235 matches 0.124, 0.123 and 0.12350, not 0.122. Where the two
  print different scales, the less precise must carry at least 4
  significant digits for that, in any notation, so 0.1 is not 0.149 and
  1.5e10 is not 15999999999, while 25.51 is 25.5075.
  Text must be equal after trailing spaces are dropped, since a CHAR(n)
  value comes back padded to n and the standard compares such values as
  if the shorter were padded with spaces under a PAD SPACE collation
  (ISO/IEC 9075-2:2023, 4.3.2). Every runner writes NULL as \\N, a text of
  backslashes then N with one backslash more, and the empty string as ""
  (lib/csvnull.py), so no two of them read alike. A timestamp with a zero fraction
  is the same timestamp without one. A timestamp at midnight is the date it
  falls on, since some schemas keep the TPC-H dates in TIMESTAMP columns
  where others have DATE (HammerDB's schemas differ so by system).
Rows are compared in order. When the same rows come back in another order,
the reorder is allowed only where the query's ORDER BY leaves the order
open, that is among rows with equal sort keys or when there is no ORDER BY.
Where a LIMIT really cut the rows, as the query returned as many rows as
the LIMIT asks for, the rows tied at the cut may differ only when a tie
crosses it, that is when the row past the cut has the last row's sort
keys on both systems. The untimed rows pass gives that row
(runN/next/rows, from lib/sqlscan.py's texts), and the row before an
OFFSET window the same way for the ties at its start. A LIMIT with no
ORDER BY may return any rows of that count, so its timed rows are checked
only by their count, their status and their number of columns, and its
answer is checked by the untimed pass that adds ORDER BY every output
column (runN/exact/rows), which must be there and match exactly. A LIMIT that returned fewer rows cut
nothing, and then every row must match. The sort
keys and the LIMIT are found in NAME.sql of the queries directory beside
the rows directory (the texts the run used), or else of QUERY_DIR. A
reorder that cannot be judged, for want of the query text or of a sort
key among the output columns, counts as a difference.

Differences the systems are expected to show are listed in the expected
file, each with a scope that says how far the rows may differ, for that
pair of systems in either order and for one case or every case. The
expected file itself describes its lines. An entry never covers a failed
query or a missing rows file, and a query listed twice for one pair and
case is an error. The case is CASE, or else the first part of
CASE/runN/rows under each system's directory, or else the name of the
directory given.
"""
import argparse, csv, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lib.sqlscan import cut_of, order_info  # noqa: E402
from decimal import Decimal, InvalidOperation, ROUND_DOWN, ROUND_HALF_EVEN, ROUND_HALF_UP, getcontext

ap = argparse.ArgumentParser(usage='compare.py DIR_A DIR_B --names A B [--systems SYS_A SYS_B] [--queries QUERY_DIR] '
                                   '[--expected FILE] [--case CASE]')
ap.add_argument('dir_a')
ap.add_argument('dir_b')
ap.add_argument('--names', nargs=2, required=True)
ap.add_argument('--systems', nargs=2)
ap.add_argument('--queries')
ap.add_argument('--expected')
ap.add_argument('--case')
A = ap.parse_args()
tdir, odir = A.dir_a, A.dir_b
qarg = qdir = A.queries
tname, oname = A.names
tsys, osys = A.systems or A.names


def parse_expected(path):
    """The entries of an expected file for this pair, by (query, case)."""
    out, seen = {}, {}
    with open(path) as f:
        for n, l in enumerate(f, 1):
            if not l.strip() or l.startswith('#'):
                continue
            x = l.split()
            where = '%s line %d' % (path, n)
            if len(x) < 6 or x[4] not in ('multiset', 'value', 'rows', 'check', 'scale'):
                sys.exit('compare.py: %s is not SYSTEM SYSTEM QUERY CASE SCOPE ... REASON with a scope of multiset, value, rows, check or scale' % where)
            sys_a, sys_b, q, case, scope = x[:5]
            e = dict(scope=scope)
            if scope == 'multiset':
                rest = x[5:]
            elif scope == 'check':
                ok = len(x) > 9 and x[5] in ('mean', 'regex') and x[6] in (sys_a, sys_b)
                if ok and x[5] == 'mean':
                    m = re.match(r'^(\d+),(\d+)$', x[8])
                    ok = bool(m)
                    if ok:
                        e.update(cell=(int(m.group(1)), int(m.group(2))))
                    rest = x[9:]
                elif ok:
                    ok = x[9].isdigit() and len(x) > 10
                    e.update(keys=x[8], column=int(x[9]) if x[9].isdigit() else 0)
                    rest = x[10:]
                if not ok:
                    sys.exit('compare.py: %s is not SYSTEM SYSTEM QUERY CASE check mean SYSTEM CHECK ROW,COLUMN REASON '
                             'or SYSTEM SYSTEM QUERY CASE check regex SYSTEM CHECK KEYS COLUMN REASON' % where)
                e.update(kind=x[5], owner=x[6], check=x[7])
            elif scope == 'scale':
                if len(x) < 8 or not x[5].isdigit() or not x[6].isdigit() or x[7].split('=', 1)[0] not in (sys_a, sys_b) or '=' not in x[7]:
                    sys.exit('compare.py: %s is not SYSTEM SYSTEM QUERY CASE scale COLUMN DIGITS SYSTEM=DECIMALS REASON' % where)
                e.update(column=int(x[5]), digits=int(x[6]), short=x[7].split('=', 1)[0], decimals=int(x[7].split('=', 1)[1]))
                rest = x[8:]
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
            key = (frozenset((sys_a, sys_b)), q, case)
            if key in seen:
                sys.exit('compare.py: %s lists %s %s %s %s again, after line %d' % (where, sys_a, sys_b, q, case, seen[key]))
            seen[key] = n
            # An entry is of two systems, and the run's names of them may be
            # labels, so the names it holds become the labels. Two labels of
            # one system take no entry.
            if tsys != osys and {sys_a, sys_b} == {tsys, osys}:
                tr = {tsys: tname, osys: oname}
                for k in ('owner', 'short'):
                    if k in e:
                        e[k] = tr[e[k]]
                if 'values' in e:
                    e['values'] = {tr[k]: v for k, v in e['values'].items()}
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
# The fewest significant digits the less precise of two numbers printed at
# different scales may agree to.
MIN_DIGITS = 4


def norm_text(x):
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
        if a.as_tuple().exponent == b.as_tuple().exponent:
            return False
        if a.as_tuple().exponent < b.as_tuple().exponent:
            a, b = b, a
        # a is the less precise side, at another scale than b, as equal
        # scales and unequal values differ. It must carry at least
        # MIN_DIGITS significant digits, so 0.1 is not 0.149.
        if sig_digits(a) < MIN_DIGITS:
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
    """The status of each query in the pass that kept its rows, pass 1 of a
    timed run or pass 0 of an untimed one, from the log beside the rows
    directory, rows.log where an untimed pass followed a timed set of
    another client, else client.log."""
    p = os.path.join(os.path.dirname(rowsdir), 'rows.log')
    if not os.path.exists(p):
        p = os.path.join(os.path.dirname(rowsdir), 'client.log')
    out = {}
    if os.path.exists(p):
        with open(p, errors='replace') as f:
            for l in f:
                x = l.split()
                if len(x) == 6 and x[0] == 'Q' and x[2] == 'pass' and x[3] in ('0', '1'):
                    if x[3] == '1' or x[1] not in out:
                        out[x[1]] = 'ok' if NUM.match(x[4]) else x[4]
    return out


# --- the sort keys of a query ---------------------------------------------
# The scanning lives in lib/sqlscan.py, shared with the rows texts.

def query_text(name):
    p = os.path.join(qdir or '', name + '.sql')
    if not qdir or not os.path.exists(p):
        return None
    with open(p, encoding='utf-8') as f:
        return f.read()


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


# The run directories of the pair being compared, for the rows of the
# untimed passes beside them.
RUNS = {}


def side_rows(sysname, kind, name):
    """The rows of an untimed pass (next, exact or checks) of one system's
    run, or None when that pass has no rows of the query."""
    p = os.path.join(RUNS.get(sysname, ''), kind, 'rows', name + '.p1')
    return read_rows(p) if os.path.exists(p) else None


def tie_crosses(name, end, keys, ka, kb):
    """Whether a tie really crosses an end of the LIMIT window on both
    systems, as the row past it (end 'last') or before it (end 'first') in
    the next pass has the sort keys of the window's row at that end."""
    sql = query_text(name)
    n, off = cut_of(sql) if sql else (None, None)
    if n is None:
        return False
    for sysname, k in ((tname, ka), (oname, kb)):
        rows = side_rows(sysname, 'next', name)
        want = n + (2 if off else 1)
        if rows is None or len(rows) != want or any(max(keys) >= len(r) for r in rows):
            return False
        r = rows[-1] if end == 'last' else rows[0]
        if not row_same([r[c] for c in keys], k[-1] if end == 'last' else k[0]):
            return False
    return True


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
        # of an OFFSET window, and only where the next pass shows the row
        # past that end tied on both systems.
        cut = limit and ((j == len(a) - 1 and q_cut(name, len(a)) and tie_crosses(name, 'last', keys, ka, kb))
                         or (i == 0 and q_offset(name) and tie_crosses(name, 'first', keys, ka, kb)))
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
    # A LIMIT with no ORDER BY may return any rows of its count, which the
    # exact pass, ordered by every column, then checks.
    if j is None and not multiset and q_limit(q, len(a)) and not order_info(query_text(q))[1]:
        missing = [n for n in (tname, oname) if side_rows(n, 'exact', q) is None]
        if missing:
            return 'the LIMIT has no ORDER BY, and %s has no rows of the exact pass to check' % ' and '.join(missing), False
        if len({len(r) for r in a + b}) > 1:
            return 'the LIMIT has no ORDER BY, and the rows have different numbers of columns', False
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
    if e['scope'] == 'check':
        return as_checked(e, q, a, b)
    if e['scope'] == 'scale':
        return as_scaled(e, q, a, b)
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


def scaled_same(x, y, decimals, digits):
    """Whether x, printed with exactly decimals places and at least digits
    significant digits, is y rounded either way or truncated to them."""
    if not NUM.match(x) or not NUM.match(y) or 'e' in x.lower():
        return False
    a, b = Decimal(x), Decimal(y)
    if a.as_tuple().exponent != -decimals or sig_digits(a) < digits:
        return False
    q = Decimal(1).scaleb(-decimals)
    return a in (b.quantize(q, ROUND_HALF_EVEN), b.quantize(q, ROUND_HALF_UP), b.quantize(q, ROUND_DOWN))


def as_scaled(e, q, a, b):
    """A scale entry. In one column, the system that prints a fixed scale
    gives the other's value at that scale, with fewer significant digits
    than the usual rules ask for, though no fewer than the entry's. Every
    other value must match."""
    col, short = e['column'], e['short']
    rows = {tname: a, oname: b}
    x, y = rows[short], rows[oname if short == tname else tname]
    if len(x) != len(y):
        return False, 'the systems give %d and %d rows' % (len(x), len(y))
    for k, (r, t) in enumerate(zip(x, y), 1):
        if len(r) < col or len(t) < col:
            return False, 'row %d has no column %d' % (k, col)
        if not same(r[col - 1], t[col - 1]) and not scaled_same(r[col - 1], t[col - 1], e['decimals'], e['digits']):
            return False, '%s gives %s at row %d column %d, which is not %s at %d decimals with %d significant digits' % (
                short, r[col - 1], k, col, t[col - 1], e['decimals'], e['digits'])
    blank = lambda rs: [[v if n + 1 != col else '' for n, v in enumerate(row)] for row in rs]
    why, _ = judge(q, blank(a), blank(b))
    if why:
        return False, 'beside column %d, ' % col + why
    return True, '%s gives column %d at %d decimals' % (short, col, e['decimals'])


def check_rows(owner, name):
    """The rows of the owner's check text NAME, or (None, why)."""
    st = statuses(os.path.join(RUNS.get(owner, ''), 'checks', 'rows')).get(name, 'ok')
    rows = side_rows(owner, 'checks', name)
    if st != 'ok' or rows is None:
        return None, '%s\'s check %s gave %s' % (owner, name, st if st != 'ok' else 'no rows')
    return rows, None


def as_checked(e, q, a, b):
    """A check entry, the owner's untimed check texts giving the answer the
    other system's timed rows must match. The owner's own timed rows then
    differ from it only where the entry allows."""
    own = e['owner']
    other = oname if own == tname else tname
    rows = {tname: a, oname: b}
    chk, why = check_rows(own, e['check'])
    if chk is None:
        return False, why
    if e['kind'] == 'mean':
        # The check gives the exact sum and the count, so the mean of the
        # cell comes from their quotient at full precision.
        r, c = e['cell']
        if not chk or len(chk[0]) < 2 or not INT.match(chk[0][0]) or not INT.match(chk[0][1]) or int(chk[0][1]) == 0:
            return False, '%s\'s check %s gives no integer sum and count' % (own, e['check'])
        ctx = getcontext().copy()
        ctx.prec = 60
        mean = ctx.divide(Decimal(chk[0][0]), Decimal(chk[0][1]))
        x = rows[other]
        if len(x) < r or len(x[r - 1]) < c:
            return False, '%s has no row %d column %d' % (other, r, c)
        if not same(x[r - 1][c - 1], format(mean, 'f')):
            return False, '%s gives %s at row %d column %d, the exact mean is %s' % (other, x[r - 1][c - 1], r, c, format(mean, 'f'))
        blank = lambda rs: [[v if (k + 1, n + 1) != (r, c) else '' for n, v in enumerate(row)] for k, row in enumerate(rs)]
        why, _ = judge(q, blank(a), blank(b))
        if why:
            return False, 'beside the mean, ' + why
        return True, '%s gives the exact mean of %s\'s check, and %s\'s own cell is not checked' % (other, own, own)
    # regex: the other system must give the check's rows, and the owner's
    # timed rows may differ from them only in the rows the keys text names.
    why, _ = judge(q, rows[other], chk)
    if why:
        return False, '%s against %s\'s check %s, %s' % (other, own, e['check'], why)
    keys, why = check_rows(own, e['keys'])
    if keys is None:
        return False, why
    keys = [k[0] for k in keys if k]
    col = e['column']
    named = lambda row: len(row) >= col and any(same(row[col - 1], k) for k in keys)
    x, y = [r for r in rows[own] if not named(r)], [r for r in chk if not named(r)]
    dropped = len(rows[own]) - len(x) + len(chk) - len(y)
    if abs(len(x) - len(y)) > dropped or not all(row_same(r, t) for r, t in zip(x, y)):
        return False, '%s\'s rows differ from its check %s beyond the %d keys of %s' % (own, e['check'], len(keys), e['keys'])
    return True, '%s matches %s\'s check %s, and %s differs from it only in the rows of the %d keys of %s' % (
        other, own, e['check'], own, len(keys), e['keys'])


def case_of(rel):
    """The case a rows directory belongs to, CASE/runN/rows under a
    system's directory, or the system's case directory itself."""
    if A.case:
        return A.case
    parts = rel.split(os.sep)
    return parts[0] if len(parts) > 2 else os.path.basename(os.path.normpath(tdir))


def rows_dirs(d):
    """The rows directories to pair, all but those of the next and checks
    passes, which the rules read beside the timed rows."""
    out = set()
    for root, _, _ in os.walk(d):
        rel = os.path.relpath(root, d)
        if os.path.basename(root) == 'rows' and not {'next', 'checks'} & set(rel.split(os.sep)[:-1]):
            out.add(rel)
    return out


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
    RUNS.clear()
    RUNS.update({tname: os.path.dirname(ta), oname: os.path.dirname(ob)})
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
