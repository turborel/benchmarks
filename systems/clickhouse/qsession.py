#!/usr/bin/env python3
"""One persistent ClickHouse session over HTTP with keep-alive (one TCP
connection for the whole unit). Runs every query of QUERY_DIR PASSES+1
times, pass 0 the warm-up, and prints one line each
    Q NAME pass P SECONDS START_EPOCH
SECONDS is the runner's clock around the statement, from sending it to
the receipt of the last byte of its reply, before anything is parsed, the
same rule as for every system (RULES.md). The server sends a reply only
when the query has ended (wait_end_of_query), so an error that comes after
the first rows still reaches the status. A reply that carries
X-ClickHouse-Exception-Code, or DB::Exception in its body, is an error
even with status 200. Pass 1's rows go to RESULT_DIR/NAME.p1 as CSV, or
pass 0's when PASSES is 0, the untimed rows passes. ClickHouse writes NULL
as a sentinel drawn for the run, and the rows are rewritten after the
clock stops in the form every runner writes (lib/csvnull.py).
    qsession.py PORT DB QUERY_DIR PASSES RESULT_DIR TIMEOUT_SECONDS"""
import glob, http.client, os, sys, time, urllib.parse
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'lib'))
from csvnull import normalize, sentinel  # noqa: E402
port, db, qd, passes, res, to = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5], int(sys.argv[6])
os.makedirs(res, exist_ok=True)
conn = http.client.HTTPConnection('127.0.0.1', int(port), timeout=to + 30)
NULL = sentinel()
# A decimal keeps its trailing zeros, so it prints at its scale, as the
# rows checks compare it (0.0400, not 0.04).
path = '/?' + urllib.parse.urlencode({'database': db, 'default_format': 'CSV', 'max_execution_time': to, 'wait_end_of_query': 1,
                                      'output_format_decimal_trailing_zeros': 1, 'format_csv_null_representation': NULL})
qs = sorted(glob.glob(os.path.join(qd, 'q*.sql')))
for p in range(passes + 1):
    for f in qs:
        n = os.path.basename(f)[:-4]
        sql = open(f, encoding='utf-8').read().strip().rstrip(';')
        start = time.time()
        t0 = time.perf_counter()
        try:
            conn.request('POST', path, body=sql.encode())
            r = conn.getresponse()
            body = r.read()
            t = '%.4f' % (time.perf_counter() - t0)
            if r.status != 200 or r.getheader('X-ClickHouse-Exception-Code') or b'DB::Exception' in body:
                msg = body.decode(errors='replace')
                t = 'TIMEOUT' if 'TIMEOUT_EXCEEDED' in msg else 'ERROR'
                print('%s pass %d: %s' % (n, p, msg[:300]), file=sys.stderr)
                body = b''
        except Exception as e:  # a dropped connection: report it and open a new one
            t = 'ERROR'; body = b''
            print('%s pass %d: %s' % (n, p, e), file=sys.stderr)
            conn.close(); conn = http.client.HTTPConnection('127.0.0.1', int(port), timeout=to + 30)
        print('Q %s pass %d %s %.6f' % (n, p, t, start), flush=True)
        if p == min(passes, 1):
            with open(os.path.join(res, n + '.p1'), 'w', encoding='utf-8', newline='') as o:
                o.write(normalize(body.decode('utf-8', errors='surrogateescape'), NULL))
