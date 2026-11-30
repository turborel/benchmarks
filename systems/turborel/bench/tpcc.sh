# Turborel's TPROC-C hooks, through the HammerDB fork's Turborel driver.
DB=TPCC
HDB_PREFIX=trel
hdb_conn() { echo "dbset db trel"; echo "diset connection trel_host 127.0.0.1"; echo "diset connection trel_port $TR_PORT"; }
# Options of one step beyond the shared ones, none for Turborel.
hdb_extra() { :; }
