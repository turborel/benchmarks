# Turborel's TPROC-H hooks, through the HammerDB fork's Turborel driver.
# HammerDB's user and schema are both TPCH.
DB=TPCH
HDB_PREFIX=trel
hdb_conn() { echo "dbset db trel"; echo "diset connection trel_host 127.0.0.1"; echo "diset connection trel_port $TR_PORT"; }
# Options of one step beyond the shared ones, none for Turborel.
hdb_extra() { :; }
# The driver whose query texts the timed sets run, in the fork's tree.
hdb_driver() { echo src/turborel/trelolap.tcl; }
# HammerDB's build makes the schema as its user (CreateUserSchema).
hdb_prepare() { sys_create_db "$DB"; }
