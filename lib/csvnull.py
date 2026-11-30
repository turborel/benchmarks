#!/usr/bin/env python3
"""The one CSV form every runner writes a query's rows in, so the rows
checks can tell NULL, the empty string and any text apart. NULL is \\N,
unquoted. A text of one or more backslashes then N, \\N among them, gets
one backslash more, so no text reads as NULL and no two texts read alike.
The empty string is "", and a value is quoted when it is empty or holds a
comma, a double quote, CR or LF, its double quotes doubled.

A client gives its NULLs as a sentinel, a string drawn at random for the
run (sentinel), which no value of a query's rows equals.

    csvnull.py SENTINEL < CSV > CSV
        Rewrite a client's CSV, NULL written as SENTINEL, in this form."""
import csv, io, re, secrets, sys

ESCAPED = re.compile(r'\\+N')


def sentinel():
    return 'NULL-' + secrets.token_hex(16)


def field(v, null):
    if v == null:
        return '\\N'
    if ESCAPED.fullmatch(v):
        v = '\\' + v
    if v == '' or re.search(r'[,"\r\n]', v):
        return '"%s"' % v.replace('"', '""')
    return v


def normalize(text, null):
    """text, CSV whose NULLs are null, in the suite's form."""
    return ''.join(','.join(field(v, null) for v in row) + '\n' for row in csv.reader(io.StringIO(text, newline='')))


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__.split('\n\n')[-1])
    sys.stdout.write(normalize(sys.stdin.read(), sys.argv[1]))
