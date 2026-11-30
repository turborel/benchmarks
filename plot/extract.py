#!/usr/bin/env python3
"""Turn the raw files of one measured run directory (a directory holding
manifest.txt) into tab-separated files that aggregate.py reads. Every
series is in seconds from epoch_start of the run, and monitor rows after
epoch_end are dropped, as a monitor may outlive the run.

    extract.py KIND RUN_DIR OUT_DIR        KIND is sysbench, tpcc or olap

Writes, as the inputs exist,
  summary.tsv  key and value lines. status is ok or failed, and reason
               says why a run failed. aggregate.py fails on any failed run.
  tput.tsv     sysbench, one row a second
               sec tps qps p50 p95 p99 max err_s reconn_s
  nopm.tsv     TPC-C, one row for each step of nopm.log in the timed window
               sec (from the window start) nopm
               sec (from the window start) p95_ms p99_ms
  xtprof.tsv   TPC-C, the end-of-run summary of HammerDB's time profile
               transaction calls p50_ms p95_ms p99_ms
  queries.tsv  analytic runs, query pass seconds start_sec status
  vmstat.tsv   sec r b us sy id wa cs in free_gb cache_gb cache_pct (of the RAM)
  iostat.tsv   sec r_s w_s rMB_s wMB_s r_await w_await util, for the disk
               named in the manifest
  mpstat.tsv   sec server_busy client_busy (percent, mean over the cores)

The sysstat logs are read in the C locale ISO form the monitors write (host
line removed) and also in the older en_US form with 12-hour stamps. Local
clock stamps are turned into epoch seconds without the machine's time
zone. The offset comes from iostat's ISO stamps, which carry it, or else
from the first monitor sample, which mon.sh takes just before epoch_start.
"""
import calendar, os, re, statistics, sys
# A virtual user's error line, as lib/common.sh's VU_ERROR_RE.
VU_ERROR = re.compile(r'^Vuser [0-9]+:.*(error|failed|sqlstate|sqlcode)', re.I)

if len(sys.argv) != 4 or sys.argv[1] not in ('sysbench', 'tpcc', 'olap'):
    sys.exit('usage: extract.py sysbench|tpcc|olap RUN_DIR OUT_DIR')
kind, run, out = sys.argv[1:4]
os.makedirs(out, exist_ok=True)


def die(msg):
    sys.exit('extract.py: %s: %s' % (run, msg))


def lines(name):
    p = os.path.join(run, name)
    if not os.path.exists(p):
        return None
    with open(p, errors='replace') as f:
        return f.read().splitlines()


def write(name, header, rows):
    with open(os.path.join(out, name), 'w') as f:
        f.write('# ' + header + '\n')
        for r in rows:
            f.write('\t'.join(str(x) for x in r) + '\n')


man, settings = {}, []
for l in lines('manifest.txt') or die('no manifest.txt'):
    k, sep, v = l.partition(':')
    k = k.strip()
    if sep and k.startswith('setting '):
        settings.append(('setting_' + k[8:].strip(), v.strip()))
    elif sep and k and ' ' not in k:
        man.setdefault(k, v.strip())
for k in ('system', 'version', 'epoch_start', 'epoch_end', 'exit_code'):
    if not man.get(k):
        die('manifest.txt has no %s' % k)
t0 = float(man['epoch_start'])
tend = float(man['epoch_end']) - t0
exit_code = int(man['exit_code'])
summary = [('system', man['system']), ('version', man['version']), ('exit_code', exit_code),
           ('epoch_start', man['epoch_start']), ('epoch_end', man['epoch_end'])]
for k in sorted(man):
    if k.startswith('durability_') or k.endswith('commit') or k in ('server_workers', 'prewarm', 'hugepages'):
        summary.append((k, man[k]))
summary += settings
# Checkpoints in the timed window, "N", or "N wal W" for a system whose
# checkpoints may also begin by a log size trigger, W being those.
if man.get('checkpoints'):
    m = re.match(r'^(\d+)(?:\s+wal\s+(\d+))?$', man['checkpoints'])
    if not m:
        die('manifest.txt checkpoints line is not "N" or "N wal W": ' + man['checkpoints'])
    summary.append(('checkpoints', m.group(1)))
    summary.append(('checkpoint_planned', man.get('checkpoint_planned', '')))
    if m.group(2) is not None:
        summary.append(('checkpoints_wal', m.group(2)))
failures = []
cl = lines('client.log')
if cl is None:
    failures.append('no client.log')
    cl = []


# --- local clock stamps without the machine's time zone -------------------

def naive(y, mo, d, h, mi, s):
    """Seconds since the epoch of a local stamp read as if it were UTC."""
    return calendar.timegm((y, mo, d, h, mi, s, 0, 0, 0))


def h24(h, ampm):
    if ampm == 'AM':
        return 0 if h == 12 else h
    if ampm == 'PM':
        return h if h == 12 else h + 12
    return h


ISO = re.compile(r'^(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)([+-]\d\d:?\d\d)?\s*$')
USD = re.compile(r'^(\d\d)/(\d\d)/(\d{2}|\d{4}) (\d\d):(\d\d):(\d\d)(?: ([AP]M))?\s*$')
VMS = re.compile(r'(\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d):(\d\d)\s*$')
MPS = re.compile(r'^(\d\d):(\d\d):(\d\d)(?:\s+([AP]M))?\s+(all|\d+)\s')


def iostat_stamp(l):
    """(naive seconds, zone offset in seconds or None) of an iostat -t stamp line."""
    m = ISO.match(l)
    if m:
        y, mo, d, h, mi, s = (int(x) for x in m.groups()[:6])
        off = None
        if m.group(7):
            z = m.group(7).replace(':', '')
            off = (1 if z[0] == '+' else -1) * (int(z[1:3]) * 3600 + int(z[3:5]) * 60)
        return naive(y, mo, d, h, mi, s), off
    m = USD.match(l)
    if m:
        mo, d, y, h, mi, s = (int(x) for x in m.groups()[:6])
        y += 2000 if y < 100 else 0
        return naive(y, mo, d, h24(h, m.group(7)), mi, s), None
    return None


io = lines('iostat.log')
vm = lines('vmstat.log')
# The machine's RAM, from the manifest's mem_gb (free -g), for the page
# cache's share of it.
RAM_KB = int(man.get('mem_gb') or 0) * 2**20
mp = lines('mpstat.log')


def zone_offset():
    for l in io or []:
        st = iostat_stamp(l)
        if st and st[1] is not None:
            return st[1]
    first = None
    for l in vm or []:
        m = VMS.search(l)
        if m:
            first = naive(*(int(x) for x in m.groups()))
            break
    if first is None:
        for l in io or []:
            st = iostat_stamp(l)
            if st:
                first = st[0]
                break
    if first is not None:
        return round((first - t0) / 900.0) * 900
    for l in mp or []:
        m = MPS.match(l)
        if m:
            tod = h24(int(m.group(1)), m.group(4)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
            d = (tod - t0 % 86400) % 86400
            d = d - 86400 if d > 14 * 3600 else d
            return round(d / 900.0) * 900
    return 0


OFF = zone_offset()

# vmstat -t -w -n 1: columns named by its second header line, stamp last.
if vm:
    names, rows = None, []
    for l in vm:
        p = l.split()
        if p and p[0] == 'r' and 'id' in p:
            names = p
            continue
        m = VMS.search(l)
        if not (m and names and p[0].isdigit()):
            continue
        s = naive(*(int(x) for x in m.groups())) - OFF - t0
        if s > tend + 1:
            break
        if s < -1:
            continue
        c = dict(zip(names, p))
        rows.append(('%d' % round(s), c['r'], c['b'], c['us'], c['sy'], c['id'], c['wa'], c['cs'], c['in'],
                     '%.2f' % (int(c['free']) / 2**20), '%.2f' % (int(c['cache']) / 2**20),
                     '%.1f' % (100.0 * int(c['cache']) / RAM_KB if RAM_KB else 0)))
    write('vmstat.tsv', 'sec r b us sy id wa cs in free_gb cache_gb cache_pct (of the RAM)', rows)
    # The page cache at the start and the end of the window, for the table.
    if rows:
        summary += [('page_cache_gb_start', rows[0][10]), ('page_cache_gb_end', rows[-1][10])]

# iostat -x -t -y -m DISK 1: the device is the one the manifest names.
if io:
    disk = (man.get('disk') or '').split()
    if not disk:
        die('manifest.txt names no disk, so iostat.log cannot be read')
    disk = disk[0]
    hdr, stamp, rows, seen = None, None, [], False
    for l in io:
        st = iostat_stamp(l)
        if st:
            stamp = st[0] - (st[1] if st[1] is not None else OFF) - t0
            if stamp > tend + 1:
                break
            continue
        p = l.split()
        if p and p[0] == 'Device':
            hdr = p
            continue
        if hdr and p and p[0] == disk:
            seen = True
            if stamp is not None and stamp >= -1:
                d = dict(zip(hdr, p))
                rows.append(('%d' % round(stamp), d['r/s'], d['w/s'], d['rMB/s'], d['wMB/s'], d['r_await'], d['w_await'], d['%util']))
    # iostat's first report comes a second after it starts, so a run of less
    # than two seconds may end before it; any longer run without one fails.
    if not seen and tend >= 2:
        die('iostat.log has no rows for %s, the disk the manifest names' % disk)
    write('iostat.tsv', 'sec r_s w_s rMB_s wMB_s r_await w_await util', rows)

# mpstat -P ALL 1: busy is 100 less idle, averaged over the server cores and
# over the client cores the manifest lists. Stamps are a time of day only,
# so the day is the one that puts the first sample nearest epoch_start, and
# it moves on at midnight.
if mp:
    server = set(int(c) for c in man.get('server_cpus', '').split(',') if c)
    client = set(int(c) for c in man.get('client_cpus', '').split(',') if c)
    if not server:
        die('manifest.txt lists no server_cpus, so mpstat.log cannot be read')
    acc, base, prev = {}, None, None
    for l in mp:
        m = MPS.match(l)
        if not m or m.group(5) == 'all':
            continue
        tod = h24(int(m.group(1)), m.group(4)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
        if base is None:
            local0 = t0 + OFF
            base = local0 - local0 % 86400
            e = base + tod - OFF
            if e - t0 > 43200:
                base -= 86400
            elif t0 - e > 43200:
                base += 86400
        e = base + tod - OFF
        while prev is not None and e < prev - 3600:
            base += 86400
            e += 86400
        prev = e
        s = e - t0
        if s > tend + 1:
            break
        if s < -1:
            continue
        c = int(m.group(5))
        idle = float(l.split()[-1])
        a = acc.setdefault(round(s), [[], []])
        if c in server:
            a[0].append(100 - idle)
        elif c in client:
            a[1].append(100 - idle)
    rows = []
    for s in sorted(acc):
        b, h = acc[s]
        if b:
            rows.append((s, '%.1f' % (sum(b) / len(b)), '%.1f' % (sum(h) / len(h)) if h else 'NaN'))
    write('mpstat.tsv', 'sec server_busy client_busy', rows)


# --- sysbench -------------------------------------------------------------

def total(label):
    """The count and rate of a line of sysbench's final summary, like 'reconnects:'."""
    for l in cl:
        m = re.match(r'\s*' + re.escape(label) + r'\s+(\d+)\s+\(([\d.]+) per sec', l)
        if m:
            return int(m.group(1)), float(m.group(2))
    return None


if kind == 'sysbench':
    SEC = re.compile(r'\[ (\d+)s \] thds: \d+ tps: ([\d.]+) qps: ([\d.]+).*?lat \(ms\) p50: ([\d.]+) p95: ([\d.]+) '
                     r'p99: ([\d.]+) max: ([\d.]+)(?: err/s: ([\d.]+))?(?: reconn/s: ([\d.]+))?')
    rows = []
    for l in cl:
        m = SEC.match(l)
        if m:
            rows.append(tuple(x if x is not None else 'NaN' for x in m.groups()))
    write('tput.tsv', 'sec tps qps p50 p95 p99 max err_s reconn_s', rows)
    tx, q, err, rc = total('transactions:'), total('queries:'), total('ignored errors:'), total('reconnects:')
    if exit_code != 0:
        failures.append('sysbench exited with %d' % exit_code)
    if any(l.startswith('FATAL') for l in cl):
        failures.append('sysbench printed FATAL')
    if not (tx and q and err and rc):
        failures.append('no final summary with transactions, queries, ignored errors and reconnects')
    elif not rows:
        failures.append('no per-second report lines')
    else:
        summary += [('transactions', tx[0]), ('tps', tx[1]), ('queries', q[0]), ('qps', q[1]),
                    ('ignored_errors', err[0]), ('reconnects', rc[0]),
                    # An ignored error is a transaction sysbench retried, so its
                    # rate is over all attempts; reconnects are over transactions.
                    ('error_rate', '%.6g' % (err[0] / (tx[0] + err[0]) if tx[0] + err[0] else 0)),
                    ('reconnect_rate', '%.6g' % (rc[0] / tx[0] if tx[0] else 0)),
                    # The median over the run of each second's percentile.
                    ('p95_ms_median_of_seconds', '%.4f' % statistics.median(float(r[4]) for r in rows)),
                    ('p99_ms_median_of_seconds', '%.4f' % statistics.median(float(r[5]) for r in rows))]


# --- TPC-C (HammerDB) -----------------------------------------------------
# hammerdbcli exits 1 after a good run (its quit raises a Tcl error), so its
# exit code says nothing and is only recorded. A run is good when it printed
# its result line, no virtual user failed and the consistency check passed.

if kind == 'tpcc':
    end = next((i for i, l in enumerate(cl) if 'Shutting down HammerDB CLI' in l), len(cl))
    res = [m for m in (re.search(r'TEST RESULT : System achieved (\d+) NOPM', l) for l in cl) if m]
    if len(res) != 1:
        failures.append('%d result lines in client.log, want 1' % len(res))
    else:
        summary.append(('nopm', res[0].group(1)))
    # The unit counts the error lines of the virtual users into the manifest,
    # and without that line they are counted here by the same pattern
    # (VU_ERROR_RE in lib/common.sh).
    vu_err = sum(1 for l in cl[:end] if VU_ERROR.search(l))
    if man.get('vu_errors'):
        vu_err = int(man['vu_errors'])
    if any('FINISHED FAILED' in l for l in cl):
        failures.append('a virtual user finished failed')
    cons = [l.strip() for l in lines('consistency.txt') or [] if l.strip()]
    if not cons:
        failures.append('no consistency.txt')
    elif re.match(r'consistency: ok\s*$', cons[-1]):
        summary.append(('consistency', 'ok'))
    else:
        summary.append(('consistency', cons[-1].replace('consistency:', '').strip()))
        failures.append('consistency check: ' + cons[-1])

    xt = lines('hdbxtprofile.log')
    calls, prof = 0, []
    if not xt:
        failures.append('no hdbxtprofile.log')
    else:
        insum, cur, n = False, None, None
        for l in xt:
            if 'SUMMARY OF' in l:
                insum = True
            m = re.search(r'PROC: (\w+)', l)
            if m:
                cur = m.group(1).lower()
            m = re.search(r'CALLS: (\d+)', l)
            if m:
                n = int(m.group(1))
            m = re.search(r'P99: ([\d.]+)ms\s+P95: ([\d.]+)ms\s+P75: [\d.]+ms\s+P50: ([\d.]+)ms', l)
            if m and cur and insum:
                prof.append((cur, n, m.group(3), m.group(2), m.group(1)))
                calls += n or 0
        if not prof:
            failures.append('hdbxtprofile.log has no SUMMARY section')
    write('xtprof.tsv', 'transaction calls p50_ms p95_ms p99_ms (HammerDB time profile, end of run, all virtual users)', prof)
    for tx, n, p50, p95, p99 in prof:
        summary += [('%s_calls' % tx, n), ('%s_p50_ms' % tx, p50), ('%s_p95_ms' % tx, p95), ('%s_p99_ms' % tx, p99)]
    summary += [('vu_errors', vu_err), ('calls', calls),
                ('error_rate', '%.6g' % (vu_err / calls if calls else (1 if vu_err else 0)))]

    # The ramp-up begins at the first nopm.log sample that grew, when the
    # virtual users, logged in, placed their first orders (nopm.sh), and the
    # timed window is the duration_min minutes after it, as unit.sh takes it
    # for the checkpoints. It must have a sample near its start and end. NOPM over each step is HammerDB's own definition,
    # new orders (the growth of SUM(D_NEXT_O_ID)) a minute; with steps of
    # 10 s it is 6 times the growth.
    for k in ('rampup_min', 'duration_min'):
        if not man.get(k):
            die('manifest.txt has no %s' % k)
    ramp, dur = float(man['rampup_min']), float(man['duration_min'])
    nl = []
    for l in lines('nopm.log') or []:
        p = l.split()
        if len(p) == 2 and re.match(r'^\d+(\.\d+)?$', p[0]) and p[1].isdigit():
            nl.append((float(p[0]), int(p[1])))
    if len(nl) < 3:
        failures.append('nopm.log is missing or has fewer than 3 samples')
    else:
        grew = [t for t, v in nl if v > nl[0][1]]
        want = (grew[0] if grew else nl[0][0]) + 60 * ramp
        if not grew:
            failures.append('nopm.log shows no new order')
        i0 = min(range(len(nl)), key=lambda i: abs(nl[i][0] - want))
        ws = nl[i0][0]
        i1 = min(range(len(nl)), key=lambda i: abs(nl[i][0] - (ws + 60 * dur)))
        if abs(ws - want) > 10:
            failures.append('nopm.log has no sample within 10 s of the ramp-up end')
        elif abs(nl[i1][0] - ws - 60 * dur) > 10:
            failures.append('nopm.log has no sample within 10 s of the window end, %d s after its start' % (60 * dur))
        else:
            rows = [('%.1f' % (b[0] - ws), '%.0f' % (60.0 * (b[1] - a[1]) / (b[0] - a[0])))
                    for a, b in zip(nl[i0:i1], nl[i0 + 1:i1 + 1])]
            write('nopm.tsv', 'sec (from the window start) nopm, new orders a minute over each step of nopm.log', rows)
            wl = nl[i1][0] - ws
            summary += [('window_start_s', '%.1f' % (ws - t0)), ('window_len_s', '%.1f' % wl),
                        ('nopm_sampled', '%.0f' % (60.0 * (nl[i1][1] - nl[i0][1]) / wl)),
                        ('nopm_max_step_s', '%.1f' % max(b[0] - a[0] for a, b in zip(nl[i0:i1], nl[i0 + 1:i1 + 1])))]


# --- analytic runs --------------------------------------------------------
# Benchmarks with their own pass runner print Q NAME pass P SECONDS START_EPOCH,
# SECONDS being TIMEOUT or ERROR for a failed query; pass 0 is the warm-up.
# HammerDB's TPROC-H prints "query N completed in S seconds" for each query
# of a set and no start time, so a start is taken as the sum of the times
# before it. Its exit code says nothing (see TPC-C); a set is good when all
# 22 queries completed and no line reports a failure.

if kind == 'olap':
    q = [l.split() for l in cl if l.startswith('Q ')]
    hq = [m for m in (re.search(r'query (\d+) completed in ([\d.]+) seconds', l) for l in cl) if m]
    rows = []
    if q and hq:
        failures.append('client.log mixes both query line forms')
    if q:
        if exit_code != 0:
            failures.append('the pass runner exited with %d' % exit_code)
        for r in q:
            if len(r) != 6 or r[2] != 'pass':
                failures.append('bad query line: ' + ' '.join(r))
                continue
            ok = re.match(r'^\d+(\.\d+)?$', r[4]) is not None
            rows.append((r[1], r[3], r[4] if ok else 'NaN', '%.3f' % (float(r[5]) - t0), 'ok' if ok else r[4]))
    elif hq:
        acc = 0.0
        for m in hq:
            rows.append(('q%02d' % int(m.group(1)), 1, m.group(2), '%.3f' % acc, 'ok'))
            acc += float(m.group(2))
        bad = [l for l in cl if 'Query Failed' in l or re.search(r'Error', l)]
        if bad:
            failures.append('client.log reports a failure: ' + bad[0].strip()[:200])
        if len(hq) < 22:
            failures.append('%d of 22 queries completed' % len(hq))
        summary.append(('query_sum_s', '%.3f' % acc))
    else:
        failures.append('client.log has no query lines')
    write('queries.tsv', 'query pass seconds start_sec status', rows)

summary += [('status', 'failed' if failures else 'ok'), ('reason', '; '.join(failures))]
with open(os.path.join(out, 'summary.tsv'), 'w') as f:
    for k, v in summary:
        f.write('%s\t%s\n' % (k, v))
