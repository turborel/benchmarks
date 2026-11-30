"""Whether two runs measured alike, so one may be reused into the other or
the two compared (RULES.md D7), and how a comparison names the systems of
its runs.

One check serves both. Each side is a run's manifest, or for a reuse the
plan about to run, given in the manifest's form. The two must have run
the same benchmark with the same parameters, on the same host and CPU
sets, with the same tool commits and data, from suites whose measured
files are the same (lib/fingerprint.py), and the run must have finished.
"""
import collections
import re

from lib import fingerprint

TOOLS = ('sysbench', 'hammerdb', 'dbgen')


def system_of(label, e):
    """The adapter of a manifest's system entry. A manifest from before
    labels keyed each system by its adapter's name alone."""
    return e.get('system') or label


def measure_problem(root, a, b, other, drivers, systems):
    """Why run a, by its manifest, did not measure as b does, or None, as
    the words that follow "run ID". other names b in the reason, as "this
    run" or "run ID". drivers are the benchmark's drivers and systems the
    adapters whose files must be the same. b's host_label may be None, when
    the host label is not known yet, and is then not compared."""
    if a.get('status') != 'done':
        return 'did not finish'
    if a.get('params_hash') != b.get('params_hash') or a.get('benchmark') != b.get('benchmark'):
        return 'ran other benchmark parameters than %s' % other
    if b.get('host_label') is not None and a.get('host_label') != b['host_label']:
        return 'ran on another host (%s), %s on %s' % (a.get('host_label'), other, b['host_label'])
    if a.get('cpu_sets') != b.get('cpu_sets'):
        return 'ran on CPU sets %s, %s on %s' % (a.get('cpu_sets'), other, b.get('cpu_sets'))
    deps = sorted(set(a.get('deps', {})) | set(b.get('deps', {})))
    why = fingerprint.suite_problem(root, a.get('suite', {}), b.get('suite', {}), other, a['benchmark'],
                                    a.get('params', {}).get('driver'), drivers, systems, deps)
    if why:
        return why
    ta, tb = a.get('tools', {}), b.get('tools', {})
    for t in TOOLS:
        if t in tb and tb[t].get('commit') != ta.get(t, {}).get('commit'):
            return 'ran %s %s, %s %s' % (t, ta.get(t, {}).get('commit'), other, tb[t].get('commit'))
    da, db = ta.get('dbgen', {}).get('data_sha256', {}), tb.get('dbgen', {}).get('data_sha256', {})
    for k in sorted(db):
        if k in da and da[k] != db[k]:
            return 'loaded other %s data (%s) than %s (%s)' % (k, da[k], other, db[k])
    return None


def name_part(x):
    """A version or run id as part of a label."""
    return re.sub(r'[^A-Za-z0-9._-]', '_', x)


def entries(runs):
    """The systems a comparison shows, from runs, [(run id, manifest)], in
    the runs' order and each run's own. A system one run reused from
    another, or two runs reused from one, shows once. Each keeps its label
    when no other has it, else takes its version after it, else its run's
    id. Returns the entries, each {run, label, name, entry}, and the name
    each (run id, label) of every run shows as."""
    out, by_ident, names = [], {}, {}
    for rid, m in runs:
        for lb in m.get('system_order') or list(m['systems']):
            e = m['systems'][lb]
            ident = (e['reused_from'], e.get('reused_label', lb)) if e.get('reused_from') else (rid, lb)
            if ident not in by_ident:
                by_ident[ident] = dict(run=rid, label=lb, entry=e)
                out.append(by_ident[ident])
            names[(rid, lb)] = by_ident[ident]
    count = collections.Counter(x['label'] for x in out)
    for x in out:
        x['name'] = x['label'] if count[x['label']] == 1 else '%s-%s' % (x['label'], name_part(x['entry'].get('version', '')))
    count = collections.Counter(x['name'] for x in out)
    for x in out:
        if count[x['name']] > 1:
            x['name'] = '%s-%s' % (x['label'], name_part(x['run']))
    return out, {k: x['name'] for k, x in names.items()}


def base_of(runs, names, want):
    """The name of the comparison's base, from want, a run id (that run's
    own base), a name the comparison shows, or a label that shows as one
    name alone. With no want it is the first run's base. Returns (name,
    None) or (None, why)."""
    ids = [rid for rid, _ in runs]
    want = want or ids[0]
    if want in ids:
        m = dict(runs)[want]
        return names[(want, m['base'])], None
    shown = set(names.values())
    if want in shown:
        return want, None
    hits = {n for (_, lb), n in names.items() if lb == want}
    if len(hits) == 1:
        return hits.pop(), None
    if hits:
        return None, 'base %s shows as %s; name one of them' % (want, ', '.join(sorted(hits)))
    return None, 'base %s is neither a compared run nor one of its systems (%s)' % (want, ', '.join(sorted(shown)))


def manifest(out_id, runs, chosen, base, suite, started):
    """The manifest of a comparison, naming its source runs and the run
    and label each of its systems comes from."""
    first = runs[0][1]
    systems = {}
    for x in chosen:
        e = dict(x['entry'], system=system_of(x['label'], x['entry']), compared_from=dict(run=x['run'], label=x['label']))
        systems[x['name']] = e
    keep = ('benchmark', 'params', 'params_hash', 'host_label', 'cpu_sets', 'tools', 'deps', 'host', 'machine', 'notice')
    m = {k: first[k] for k in keep if k in first}
    m.update(manifest_version=1, kind='compare', run_id=out_id, base=base, system_order=[x['name'] for x in chosen],
             systems=systems, suite=suite, started_utc=started, status='running',
             compared_runs=[dict(run_id=rid, plan=m_.get('plan'), suite=m_.get('suite'), status=m_.get('status'),
                                 finished_utc=m_.get('finished_utc'), rows_check=m_.get('rows_check')) for rid, m_ in runs])
    return m
