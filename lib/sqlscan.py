"""The parts of a query text the rows checks need, found by a scan of its
tokens rather than a parser, and the texts the rows passes run.

    sqlscan.py rewrite QUERY_DIR OUT_DIR
        For each query of QUERY_DIR that cuts its rows, write the texts of
        the untimed rows passes. A LIMIT with no ORDER BY gets ORDER BY every
        output column in OUT_DIR/exact/queries, so its rows are one answer
        and compare.py takes no other. A LIMIT under an ORDER BY gets the row
        past each end of its window in OUT_DIR/next/queries, LIMIT N + 1, or
        with an OFFSET above 0 the OFFSET less 1 and LIMIT N + 2, so
        compare.py lets the rows tied at an end differ only when a tie
        really crosses it.
"""
import os, re, sys


TOKEN = re.compile(r"(--[^\n]*|/\*.*?\*/)|'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"|`[^`]*`|\w+|[^\s\w]", re.S)


def tokens_at(sql):
    """Words and symbols with their parenthesis depth and their span in the
    text, comments left out and strings kept whole. Comments and strings
    are found in one pass from the left, so a -- or /* inside a string is
    part of the string, and a quote inside a comment part of the comment."""
    out, depth = [], 0
    for m in TOKEN.finditer(sql):
        if m.group(1):
            continue
        t = m.group(0)
        if t == ')':
            depth -= 1
        out.append((t, depth, m.start(), m.end()))
        if t == '(':
            depth += 1
    return out


def tokens(sql):
    """Words and symbols at their parenthesis depth, comments and strings kept whole."""
    return [(t, d) for t, d, _, _ in tokens_at(sql)]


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




IDENT = re.compile(r'^(?:[A-Za-z_][A-Za-z0-9_$]*|"(?:[^"]|"")+")$')


def select_items(sql, spans=False):
    """The text of each output column of the last query, its alias where it
    has one, else its expression. With spans, each is (name, end, named),
    where named says whether ORDER BY may use the name as it is, an alias or
    a column reference, and end is where an alias would go."""
    full = tokens_at(sql)
    keep = {id(x): x for x in full}
    lq = last_query([(t, d, id(x)) for x, (t, d, _, _) in zip(full, full)])
    ts = [keep[i] for _, _, i in lq]
    top = [i for i, x in enumerate(ts) if x[1] == ts[0][1]]
    sel = next((i for i in top if ts[i][0].upper() == 'SELECT'), None)
    frm = next((i for i in top if sel is not None and i > sel and ts[i][0].upper() == 'FROM'), None)
    if sel is None or frm is None:
        return None
    items, cur = [], []
    for x in ts[sel + 1:frm] + [(',', ts[sel][1], 0, 0)]:
        if x[0] == ',' and x[1] == ts[sel][1]:
            if cur and cur[0][0].upper() == 'DISTINCT':
                cur = cur[1:]
            if cur:
                items.append(cur)
            cur = []
        else:
            cur.append(x)
    out = []
    for it in items:
        if any(x[0] == '*' and x[1] == ts[sel][1] and (len(it) == 1 or it[-2][0] == '.') for x in it[-1:]):
            return None
        alias = (len(it) >= 3 and it[-2][0].upper() == 'AS') or (
            len(it) >= 2 and IDENT.match(it[-1][0]) and (it[-2][0] == ')' or IDENT.match(it[-2][0])))
        column = all(IDENT.match(x[0]) or x[0] == '.' for x in it) and len(it) % 2 == 1
        name = it[-1][0] if alias else sql[it[0][2]:it[-1][3]]
        out.append((name, it[-1][3], alias or column) if spans else name)
    return out


def cut_tokens(sql):
    """The tokens of the last query's LIMIT, FETCH FIRST or TOP count and
    of its OFFSET count, as (token, kind), at the query's own depth."""
    full = tokens_at(sql)
    lq = last_query([(t, d, i) for i, (t, d, _, _) in enumerate(full)])
    ts = [full[i] for _, _, i in lq]
    base = ts[0][1] if ts else 0
    out = []
    for i, x in enumerate(ts):
        if x[1] != base:
            continue
        up = x[0].upper()
        nxt = ts[i + 1] if i + 1 < len(ts) else None
        if up in ('LIMIT', 'TOP') and nxt and nxt[0].isdigit():
            if up == 'LIMIT' and i + 3 < len(ts) and ts[i + 2][0] == ',' and ts[i + 3][0].isdigit():
                out += [(nxt, 'offset'), (ts[i + 3], 'count')]
            else:
                out.append((nxt, 'count'))
        elif up == 'FETCH' and nxt and nxt[0].upper() in ('FIRST', 'NEXT'):
            # FETCH FIRST ROW ONLY gives no count, which is 1, held by an
            # empty token where the count would go.
            n = ts[i + 2] if i + 2 < len(ts) and ts[i + 2][0].isdigit() else ('', base, nxt[3], nxt[3])
            out.append((n, 'count'))
        elif up == 'OFFSET' and nxt and nxt[0].isdigit():
            out.append((nxt, 'offset'))
    return out, ts


def replace(sql, edits):
    """sql with each (start, end, text) edit made."""
    for a, b, t in sorted(edits, reverse=True):
        sql = sql[:a] + t + sql[b:]
    return sql


def exact_text(sql):
    """The text with ORDER BY every output column, for a LIMIT with no
    ORDER BY, else None. Fails on a select list it cannot name."""
    keys, ordered, limit, _ = order_info(sql)
    if not limit or ordered:
        return None
    items = select_items(sql, spans=True)
    if not items:
        raise ValueError('its output columns cannot be named, so no ORDER BY can be added')
    # A sort key must name an output column (ISO/IEC 9075-2:2023, 7.17), so
    # an expression without a name gets one. The values stay as they are.
    edits, names = [], []
    for k, (name, end, named) in enumerate(items, 1):
        if named:
            names.append(name)
        else:
            names.append('sqlscan_c%d' % k)
            edits.append((end, end, ' AS sqlscan_c%d' % k))
    cuts, ts = cut_tokens(sql)
    first = min((t for t, _ in cuts), key=lambda x: x[2], default=None)
    at = next((x for x in ts if x[1] == ts[0][1] and x[0].upper() in ('LIMIT', 'FETCH', 'OFFSET') and x[2] <= (first[2] if first else 0)), None)
    if at is None:
        raise ValueError('its LIMIT could not be found')
    if any(x[0].upper() == 'TOP' for x in ts):
        raise ValueError('TOP cannot take an ORDER BY here')
    return replace(sql, edits + [(at[2], at[2], 'ORDER BY %s ' % ', '.join(names))])


def next_text(sql):
    """The text with the row past each end of its window, for a LIMIT under
    an ORDER BY, else None."""
    keys, ordered, limit, _ = order_info(sql)
    if not limit or not ordered:
        return None
    cuts, _ = cut_tokens(sql)
    count = [t for t, k in cuts if k == 'count']
    off = [t for t, k in cuts if k == 'offset']
    if len(count) != 1:
        raise ValueError('its LIMIT count could not be found')
    n, o = int(count[0][0] or 1), int(off[0][0]) if off else 0
    edits = [(count[0][2], count[0][3], (' %d' if not count[0][0] else '%d') % (n + (2 if o > 0 else 1)))]
    if o > 0:
        edits.append((off[0][2], off[0][3], str(o - 1)))
    return replace(sql, edits)


def rewrite(qdir, out):
    for f in sorted(os.listdir(qdir)):
        if not re.match(r'^q\d+\.sql$', f):
            continue
        with open(os.path.join(qdir, f), encoding='utf-8') as fh:
            sql = fh.read()
        for kind, fn in (('exact', exact_text), ('next', next_text)):
            try:
                t = fn(sql)
            except ValueError as e:
                sys.exit('sqlscan.py: %s: %s' % (f, e))
            if t is not None:
                d = os.path.join(out, kind, 'queries')
                os.makedirs(d, exist_ok=True)
                with open(os.path.join(d, f), 'w', encoding='utf-8') as fh:
                    fh.write(t)


if __name__ == '__main__':
    if len(sys.argv) != 4 or sys.argv[1] != 'rewrite':
        sys.exit(__doc__)
    rewrite(sys.argv[2], sys.argv[3])
