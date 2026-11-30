"""Write a run's SETTINGS.md from the adapters' configs and settings data.

Each system's config files of the benchmark become one table, a row for
each setting, read from the comments that give its default, its reason
and its source. A row whose value is its default says kept. Then come the
notes by topic (huge pages, checkpoints, query memory, caches, schema), the
benchmark's paragraph first and each system's after it, then the table of
connection and session settings, then the sources each system names.

The data is in systems/SYSTEM/settings.toml and benchmarks/NAME/settings.toml.
A row or note may name the benchmarks it is for, a benchmark, a kind
(oltp, olap) or a benchmark's driver (tpch/hammerdb). Each may add a
sources.md, and a benchmark's driver directory one of its own. Text may hold {port}, {http_port}, {period}, {window}, {major}
and {version}, filled in per run.
"""
import os
import re
import tomllib

TOPICS = ['huge_pages', 'checkpoints', 'query_memory', 'caches', 'schema']
TITLES = {'huge_pages': 'Huge pages', 'checkpoints': 'Checkpoints', 'query_memory': 'Query memory', 'caches': 'Caches', 'schema': 'Schema'}


def human(k, v):
    if k.endswith('CHANGES') and v.isdigit():
        return '{:,}'.format(int(v))
    if k.endswith('BYTES') and v.isdigit():
        n = int(v)
        for u, m in (('TiB', 2**40), ('GiB', 2**30), ('MiB', 2**20)):
            if n % m == 0 or (n >= 2**30 and m == 2**30):
                return '%s %s' % (('%d' % (n // m)) if n % m == 0 else '%.1f' % (n / m), u)
    return v


def split_default(text, n):
    m = re.match(r'(Defaults? (?:[^.]|\.\d)*)\.\s*(.*)', text)
    if not m:
        return [''] * n, text
    d = re.sub(r'^Defaults? ', '', m.group(1))
    parts = [x.strip() for x in re.split(r',? and ', d)] if n > 1 else [d]
    if len(parts) != n:
        parts = [d] * n
    return parts, m.group(2)


def conf_rows(path):
    """key = value  # default D; why [source] lines."""
    rows = []
    for line in open(path):
        m = re.match(r"^(\w+) = (\S+)\s+# default ([^;]+); (.*?)(?: \[([^\]]+)\])?$", line.rstrip('\n'))
        if m:
            rows.append((m.group(1), m.group(3), m.group(2), m.group(4), m.group(5) or ''))
    return rows


def toml_rows(path):
    """Settings under comments that open with their defaults."""
    rows, sec, com, keys = [], '', [], []

    def flush():
        if keys:
            text = ' '.join(com)
            if text.startswith('The defaults, kept'):
                ds, why = [v for _, v in keys], text
            else:
                ds, why = split_default(text, len(keys))
            for (k, v), d in zip(keys, ds):
                dd = human(k, d.replace(' ', '')) if k.endswith('BYTES') and re.match(r'^\d+$', d.replace(' ', '')) else d
                rows.append((sec + '.' + k, dd, human(k, v), why, ''))
    for line in open(path):
        line = line.rstrip('\n')
        if not line.strip():
            if keys:
                flush()
                keys = []
            com = []
            continue
        if line.startswith('[') or line.startswith('#'):
            if keys:
                flush()
                com, keys = [], []
            if line.startswith('['):
                sec = line.strip('[]')
            else:
                com.append(line[1:].strip())
        elif '=' in line:
            k, v = [x.strip() for x in line.split('=', 1)]
            keys.append((k, v.replace('_', '')))
    flush()
    return rows


def xml_rows(path):
    """Elements under a comment that opens with their defaults."""
    s = open(path).read()
    rows = []
    for m in re.finditer(r'<!--((?:(?!<!--).)*?)-->\s*((?:<(\w+)>([^<]*)</\3>\s*)+)', s, re.S):
        text = ' '.join(m.group(1).split())
        els = list(re.finditer(r'<(\w+)>([^<]*)</\1>', m.group(2)))
        ds, why = split_default(text, len(els))
        for e, d in zip(els, ds):
            rows.append((e.group(1), d, e.group(2).replace('@THREADS@', 'server cores'), why, ''))
    return rows


def file_rows(path):
    ext = os.path.splitext(path)[1]
    return {'.conf': conf_rows, '.toml': toml_rows, '.xml': xml_rows}[ext](path)


def norm(x):
    return x.strip().strip('"').replace(' ', '').lower()


def table(title, rows):
    out = ['## ' + title, '', '| Setting | Default | Here | Why |', '|---|---|---|---|']
    for k, d, v, why, src in rows:
        if d and norm(d) == norm(v):
            v = 'kept'
            why = re.sub(r'^[Kk]ept(\.|,)?\s*', '', why)
        why = why[:1].upper() + why[1:]
        w = why + (' [' + src + ']' if src else '')
        out.append('| %s | %s | %s | %s |' % (k, d, v, w.replace('|', '/')))
    return '\n'.join(out) + '\n'


def load(path):
    if not os.path.exists(path):
        return {}
    with open(path, 'rb') as f:
        return tomllib.load(f)


def applies(item, bench, kind, driver=None):
    b = item.get('benchmarks')
    return b is None or bench in b or kind in b or (driver and '%s/%s' % (bench, driver) in b)


def fill(s, vals):
    return re.sub(r'\{(\w+)\}', lambda m: str(vals.get(m.group(1), m.group(0))), s)


def write(out, root, bench, kind, systems, host_label, vals_of, versions='', driver=None, notice='', reused=None):
    """systems is [(label, system, display, version, [config files])], or
    [(system, display, version, [config files])] where each label is its
    system's name; vals_of(label) gives the placeholders of a label. Each
    label gets its table, and each system its notes, connections and
    sources once, however many labels it has."""
    systems = [x if len(x) == 5 else (x[0],) + tuple(x) for x in systems]
    bdata = load(os.path.join(root, 'benchmarks', bench, 'settings.toml'))
    md = ['# Settings changed from the defaults', '',
          'Each system runs fully durable. Every commit is synced before it is acknowledged.',
          'The values are sized for a machine with 128 GB of memory and 8 server cores. To',
          'run on another machine, scale the memory settings with its memory and the thread',
          'settings with SERVER_CPUS, by the rule each row gives, and change every system alike.',
          'A row whose value is the default says kept. Sources are the bracketed names, listed',
          'at the end.', '']
    if host_label:
        md += ['The run\'s host is %s.' % host_label, '']
    if versions:
        md += ['The versions run are %s.' % versions, '']
    for name, rid in sorted((reused or {}).items()):
        disp = next(('%s %s' % (d, v) if n != s else d for n, s, d, v, _ in systems if n == name), name)
        md += ['%s was not measured in this run. Its results are reused from run %s, of the same version, '
               'configuration, parameters, host, CPU sets, tools and measured suite files.' % (disp, rid), '']
    if notice:
        md += [notice, '']
    notes = {t: [] for t in TOPICS}
    conn = []
    sources = []
    for t in TOPICS:
        for n in bdata.get('notes', []):
            if n['topic'] == t and applies(n, bench, kind, driver):
                notes[t].append(fill(n['text'].strip(), vals_of(None)))
    done = set()
    for label, name, display, version, files in systems:
        sdata = load(os.path.join(root, 'systems', name, 'settings.toml'))
        vals = vals_of(label)
        rows = [(r['setting'], r['default'], r['here'], fill(r['why'], vals), r.get('source', ''))
                for r in sdata.get('extra', []) if applies(r, bench, kind, driver)]
        for f in files:
            rows += file_rows(f)
        md.append(table('%s %s (%s%s)' % (display, version, '' if label == name else label + '; ',
                                          ', '.join(os.path.relpath(f, root) for f in files)), rows))
        if name in done:
            continue
        done.add(name)
        for n in sdata.get('after_table', []):
            if applies(n, bench, kind, driver):
                md.append(fill(n['text'].strip(), vals) + '\n')
        for t in TOPICS:
            for n in sdata.get('notes', []):
                if n['topic'] == t and applies(n, bench, kind, driver):
                    notes[t].append(fill(n['text'].strip(), vals))
        conn += [(display, r['setting'], r['default'], fill(r['here'], vals), fill(r['why'], vals))
                 for r in sdata.get('connection', []) if applies(r, bench, kind, driver)]
        conn += [(r['client'], r['setting'], r['default'], fill(r['here'], vals), fill(r['why'], vals))
                 for r in sdata.get('client', []) if applies(r, bench, kind, driver)]
        sp = os.path.join(root, 'systems', name, 'sources.md')
        if os.path.exists(sp):
            sources.append(fill(open(sp).read().strip(), vals))
    conn += [(r['client'], r['setting'], r['default'], fill(r['here'], vals_of(None)), fill(r['why'], vals_of(None)))
             for r in bdata.get('client', []) if applies(r, bench, kind, driver)]
    for t in TOPICS:
        if notes[t]:
            md.append('## %s\n\n%s\n' % (TITLES[t], '\n\n'.join(notes[t])))
    md += ['## Connections and sessions', '',
           'Where each server listens, how the clients reach it, and the session settings the',
           'suite sets. None of these is tuning. Each adapter sets the ports and sockets on its',
           'server\'s command line, from the variables in the README.', '',
           '| System or client | Setting | Default | Here | Why |', '|---|---|---|---|---|']
    md += ['| %s | %s | %s | %s | %s |' % r for r in conn]
    bdir = os.path.join(root, 'benchmarks', bench)
    for bp in [os.path.join(bdir, 'sources.md')] + ([os.path.join(bdir, driver, 'sources.md')] if driver else []):
        if os.path.exists(bp):
            sources.append(fill(open(bp).read().strip(), vals_of(None)))
    md += ['', '## Sources', ''] + ['\n\n'.join(sources), '']
    with open(out, 'w') as f:
        f.write('\n'.join(md))
