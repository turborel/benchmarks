/* ClickBench hits.tsv (ClickHouse TSV escapes) to RFC 4180 CSV for
   Turborel's importer: escapes undone (\t \n \r \f \b \' \\), and a
   field holding a comma, quote, CR or LF quoted, and an empty field
   written as "" (Turborel's importer reads an unquoted empty field as NULL). Values are kept as they
   are. stdin to stdout, or with N PREFIX the records dealt round robin to
   N files PREFIX00.. (records, not lines, so a quoted line break stays in
   its record). A \0 (a zero byte, which an SQL character string cannot
   hold), a \N (NULL, which no column of the table takes), a line longer
   than the input buffer or a record longer than the output buffer stops it
   with an error naming the record, so no value is changed or cut silently.
   cc -O2 -o tsv2csv tsv2csv.c */
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
/* Room for a whole input line with every byte a doubled quote. */
static char out[(1 << 23) + (1 << 20)];
int main(int argc, char **argv) {
  static char line[1 << 22];
  int nf = argc > 2 ? atoi(argv[1]) : 1; FILE *fs[64]; long rec = 0;
  if (argc > 2) for (int i = 0; i < nf; i++) { char nm[4096]; snprintf(nm, sizeof nm, "%s%02d", argv[2], i);
      fs[i] = fopen(nm, "w"); if (!fs[i]) { perror(nm); return 1; } setvbuf(fs[i], NULL, _IOFBF, 1 << 20); }
  else { fs[0] = stdout; setvbuf(stdout, NULL, _IOFBF, 1 << 20); }
  while (fgets(line, sizeof line, stdin)) {
    size_t n = strlen(line);
    if (n && line[n - 1] == '\n') line[--n] = 0;
    else if (!feof(stdin)) { fprintf(stderr, "tsv2csv: record %ld is longer than %zu bytes\n", rec + 1, sizeof line - 1); return 2; }
    char *p = line; int col = 1; size_t o = 0;
    for (;;) {
      char *e = strchr(p, '\t'); size_t len = e ? (size_t)(e - p) : strlen(p);
      /* The field, quoted with every quote doubled, and its comma. */
      if (o + 2 * len + 4 > sizeof out) { fprintf(stderr, "tsv2csv: record %ld is longer than %zu bytes as CSV\n", rec + 1, sizeof out - 1); return 2; }
      if (len == 2 && p[0] == '\\' && p[1] == 'N') { fprintf(stderr, "tsv2csv: record %ld column %d is \\N, a NULL\n", rec + 1, col); return 2; }
      if (col > 1) out[o++] = ',';
      {
        char tmp[1 << 16]; char *t = tmp; size_t tl = 0; int q = 0;
        char *buf = len < sizeof tmp ? tmp : malloc(len + 1); t = buf;
        for (size_t i = 0; i < len; i++) {
          char c = p[i];
          if (c == '\\' && i + 1 < len) {
            char d = p[++i];
            switch (d) { case 't': c = '\t'; break; case 'n': c = '\n'; break; case 'r': c = '\r'; break;
              case 'f': c = '\f'; break; case 'b': c = '\b'; break;
              case '0': fprintf(stderr, "tsv2csv: record %ld column %d holds a zero byte\n", rec + 1, col); return 2;
              default: c = d; }
          }
          if (c == ',' || c == '"' || c == '\n' || c == '\r') q = 1;
          t[tl++] = c;
        }
        if (tl == 0) q = 1;  /* "" is the empty string; an unquoted empty field is NULL to the importer */
        if (q) out[o++] = '"';
        for (size_t i = 0; i < tl; i++) { if (t[i] == '"') out[o++] = '"'; out[o++] = t[i]; }
        if (q) out[o++] = '"';
        if (buf != tmp) free(buf);
      }
      if (!e) break;
      p = e + 1; col++;
    }
    if (o + 1 > sizeof out) { fprintf(stderr, "tsv2csv: record %ld is longer than %zu bytes as CSV\n", rec + 1, sizeof out - 1); return 2; }
    out[o++] = '\n';
    fwrite(out, 1, o, fs[rec++ % nf]);
  }
  for (int i = 0; i < nf; i++) if (fclose(fs[i])) { perror("close"); return 1; }
  return 0;
}
