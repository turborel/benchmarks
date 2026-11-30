-- HammerDB's TPROC-H statistics step for PostgreSQL, verbatim from
-- GatherStatistics in src/postgresql/pgolap.tcl of the pinned fork (dda274fead4816dffde8b8aa419598e9d93168fe).
set role tpch;
ANALYZE ORDERS;
ANALYZE PARTSUPP;
ANALYZE CUSTOMER;
ANALYZE PART;
ANALYZE SUPPLIER;
ANALYZE NATION;
ANALYZE REGION;
ANALYZE LINEITEM;
