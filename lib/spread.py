#!/usr/bin/env python3
"""Spread a server's threads over the isolated server cores.

When the machine boots with isolcpus, the server cores are isolated. The kernel does
not load-balance isolated cores: a process started with `taskset -c BENCH`
keeps every thread it makes on the core its parent ran on (all of them pile
onto one core). This tool does the balancing the scheduler will not do, from
user space, changing nothing in the kernel.

Two ways to run it:

  bench-spread.py PID [--cpus LIST] [--log FILE]
      what srv.sh starts: follows PID, its children and all
      their threads until PID exits or it gets SIGTERM.

  bench-spread.py --unit [--log FILE] -- CMD [ARGS...]
      a whole step run through it: makes itself a child subreaper
      (so a daemon the unit starts, as pg_ctl's postmaster, stays in its
      tree), runs CMD, follows the whole tree until CMD exits, and returns
      CMD's exit status. Every unit is spread, whatever starts its servers.

Which tasks it manages: only those whose affinity is a subset of the bench
cores, never the main thread (tid == pid) of a process whose parent this
spreader does not manage: the server's or the bench's own main thread keeps
its whole mask, so a process that sizes its pools by available_parallelism()
from it sees every bench core. A process forked by a managed one (a backend
of a postmaster) is placed whole, its main thread included. A task pinned to one core is left alone (a unit run on one core by
`taskset -c 2`, or a task another spreader placed), unless its process is one
this spreader manages, or it is a new process whose parent this spreader
manages (a backend forked by a managed postmaster inherits its one core).
Clients and monitors on the house cores are never touched.

Two spreaders never fight: a spreader manages a process only while it holds
that process's lock, /dev/shm/bench-spread/PID.lock (flock, non-blocking), so
each process has one owner. On exit a spreader gives the tasks it placed back
the whole bench set, so another spreader (one still running after
the step) can take them over.

Every --interval seconds it walks the tree. A new task is pinned to the bench
core with the least recent CPU load. Every --rebalance seconds the busiest
tasks are re-packed over the cores (longest first) when the busiest core
carries more than --skew times the mean.

Every --crowd seconds it also looks for a crowded core: two tasks each busy
on one core while another core is nearly idle. The skew test cannot see that
(two threads sharing a core load it to 1.0, no more than a core with one
busy thread), and it cost a statement's thread a core in half the runs of a
5 s query (2026-11-27: the thread that runs a statement shared a core with
a worker while the core of the worker that sat out stayed idle). A crowded
core is re-packed at once, by the loads of that short window.
"""
import argparse, fcntl, os, signal, subprocess, sys, time

HZ = os.sysconf("SC_CLK_TCK")
LOCKS = "/dev/shm/bench-spread"
PR_SET_CHILD_SUBREAPER = 36


def cpu_list(path):
    out = set()
    with open(path) as f:
        for part in f.read().strip().split(","):
            if part:
                a, _, b = part.partition("-")
                out.update(range(int(a), int(b or a) + 1))
    return out


def bench_cpus():
    """The isolated cores that are online, as common.sh works them out."""
    base = "/sys/devices/system/cpu"
    return sorted(cpu_list(f"{base}/online") & cpu_list(f"{base}/isolated"))


def tasks_of(root):
    """Every (pid, tid) under root, children included."""
    seen, stack, out = set(), [root], []
    while stack:
        pid = stack.pop()
        if pid in seen:
            continue
        seen.add(pid)
        try:
            for tid in os.listdir(f"/proc/{pid}/task"):
                out.append((pid, int(tid)))
                try:
                    with open(f"/proc/{pid}/task/{tid}/children") as f:
                        stack.extend(int(c) for c in f.read().split())
                except OSError:
                    pass
        except OSError:
            pass
    return out


def stat_fields(pid, tid):
    try:
        with open(f"/proc/{pid}/task/{tid}/stat") as f:
            return f.read().rsplit(")", 1)[1].split()
    except (OSError, IndexError):
        return None


def cpu_ticks(task):
    rest = stat_fields(*task)
    return int(rest[11]) + int(rest[12]) if rest else None


def parent_of(pid):
    rest = stat_fields(pid, pid)
    return int(rest[1]) if rest else None


class Spreader:
    def __init__(self, root, cpus, log):
        self.root, self.cpus, self.allowed, self.log = root, cpus, set(cpus), log
        self.owned = {}    # pid -> open lock file, held while managed
        self.refused = set()  # pids another spreader owns, retried each pass
        self.placed = {}   # (pid, tid) -> cpu
        self.mains = {}    # (pid, pid) -> the bench core it runs on, not moved
        self.last, self.load = {}, {}
        self.quick = {}    # (pid, tid) -> ticks at the last look for a crowded core
        os.makedirs(LOCKS, exist_ok=True)

    def own(self, pid):
        if pid in self.owned:
            return True
        try:
            f = open(f"{LOCKS}/{pid}.lock", "a")
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            try:
                f.close()
            except (NameError, OSError):
                pass
            return False
        self.owned[pid] = f
        return True

    def eligible(self, task):
        pid, tid = task
        if tid == pid and parent_of(pid) not in self.owned:
            return False
        try:
            mask = os.sched_getaffinity(tid)
        except OSError:
            return False
        if not mask <= self.allowed:
            return False
        if pid in self.owned:
            return True
        return (len(mask) > 1 or parent_of(pid) in self.owned) and self.own(pid)

    def forget(self, live):
        liveset = set(live)
        for t in [t for t in self.placed if t not in liveset]:
            self.placed.pop(t); self.last.pop(t, None); self.load.pop(t, None); self.quick.pop(t, None)
        for t in [t for t in self.mains if t not in liveset]:
            self.mains.pop(t); self.last.pop(t, None); self.load.pop(t, None); self.quick.pop(t, None)
        alive = {pid for pid, _ in live}
        for pid in [p for p in self.owned if p not in alive]:
            self.owned.pop(pid).close()

    def watch_mains(self, live):
        """Main threads of the tree on the bench cores: never moved, but
        their load counts on the core they run on."""
        for t in live:
            if t[0] != t[1]:
                continue
            rest = stat_fields(*t)
            try:
                mask = os.sched_getaffinity(t[1])
            except OSError:
                continue
            if rest and len(mask) > 1 and mask <= self.allowed and int(rest[36]) in self.allowed:
                if parent_of(t[0]) in self.owned or not self.own(t[0]):
                    continue
                if t not in self.mains:
                    self.last[t] = cpu_ticks(t) or 0
                self.mains[t] = int(rest[36])

    def tracked(self):
        return {**self.mains, **self.placed}

    def place_new(self, live):
        self.watch_mains(live)
        per_cpu = {c: 0.0 for c in self.cpus}
        count = {c: 0 for c in self.cpus}
        for t, c in self.tracked().items():
            per_cpu[c] += self.load.get(t, 0); count[c] += 1
        for t in live:
            if t in self.placed or not self.eligible(t):
                continue
            c = min(self.cpus, key=lambda c: (per_cpu[c], count[c]))
            try:
                os.sched_setaffinity(t[1], {c})
            except OSError:
                continue
            self.placed[t] = c; count[c] += 1
            per_cpu[c] += 0.5  # a new task is assumed half busy until measured
            self.last[t] = cpu_ticks(t) or 0

    def rebalance(self, window, skew):
        for t in self.tracked():
            k = cpu_ticks(t)
            if k is not None:
                self.load[t] = (k - self.last.get(t, k)) / HZ / window
                self.last[t] = k
        core = {c: 0.0 for c in self.cpus}
        for t, c in self.tracked().items():
            core[c] += self.load.get(t, 0)
        mean = sum(core.values()) / len(self.cpus)
        if mean <= 0.05 or max(core.values()) <= skew * mean:
            return
        self.repack(self.load, "rebalanced")

    def crowded(self, window):
        """Re-packs at once if two busy tasks share a core while a core is
        nearly idle, by the loads of the last `window` seconds."""
        load = {}
        for t in self.tracked():
            k = cpu_ticks(t)
            if k is not None:
                load[t] = (k - self.quick.get(t, k)) / HZ / window
                self.quick[t] = k
        # Only the tasks in the way are moved: one busy task of a shared core to a nearly idle
        # core, until no such pair is left. The rest keep their cores and their caches.
        moved = 0
        while True:
            busy = {c: [] for c in self.cpus}
            total = {c: 0.0 for c in self.cpus}
            for t, c in self.tracked().items():
                v = load.get(t, 0)
                total[c] += v
                if v >= 0.3 and t in self.placed:
                    busy[c].append(t)
            for t, c in self.mains.items():
                if load.get(t, 0) >= 0.3:
                    busy[c].append(None)  # a main thread busy there: counted, never moved
            shared = [c for c in self.cpus if len(busy[c]) >= 2 and any(t is not None for t in busy[c])]
            idle = [c for c in self.cpus if total[c] < 0.3]
            if not shared or not idle:
                break
            src = max(shared, key=lambda c: len(busy[c]))
            dst = min(idle, key=lambda c: total[c])
            t = next(t for t in busy[src] if t is not None)
            try:
                os.sched_setaffinity(t[1], {dst})
            except OSError:
                load[t] = 0.0
                continue
            self.placed[t] = dst; moved += 1
            load[t] = min(1.0, load[t] * len(busy[src]))  # what it asked for, now that it has a core
        if moved:
            print(f"{time.strftime('%H:%M:%S')} uncrowded {moved} tasks", file=self.log, flush=True)

    def repack(self, load, why):
        core = {c: 0.0 for c in self.cpus}
        for t, c in self.mains.items():
            core[c] += load.get(t, 0)
        moved = 0
        for t in sorted(self.placed, key=lambda t: -load.get(t, 0)):
            c = min(self.cpus, key=lambda c: core[c])
            core[c] += load.get(t, 0)
            if self.placed[t] != c:
                try:
                    os.sched_setaffinity(t[1], {c}); self.placed[t] = c; moved += 1
                except OSError:
                    pass
        print(f"{time.strftime('%H:%M:%S')} {why} {moved} tasks; "
              f"core load {', '.join(f'{c}:{v:.2f}' for c, v in core.items())}",
              file=self.log, flush=True)

    def release(self):
        """Gives every placed task the whole bench set back, and the locks."""
        for t in self.placed:
            try:
                os.sched_setaffinity(t[1], self.allowed)
            except OSError:
                pass
        self.placed.clear()
        for f in self.owned.values():
            f.close()
        self.owned.clear()

    def run(self, until_done, a):
        next_rb = time.monotonic() + a.rebalance
        next_cr = time.monotonic() + a.crowd
        try:
            while not until_done():
                live = tasks_of(self.root)
                self.forget(live)
                self.place_new(live)
                now = time.monotonic()
                if now >= next_rb:
                    self.rebalance(a.rebalance + (now - next_rb), a.skew)
                    next_rb = now + a.rebalance
                if a.crowd > 0 and now >= next_cr:
                    self.crowded(a.crowd + (now - next_cr))
                    next_cr = now + a.crowd
                time.sleep(a.interval)
        finally:
            self.release()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pid", type=int, nargs="?")
    ap.add_argument("--unit", action="store_true")
    ap.add_argument("--cpus")
    ap.add_argument("--interval", type=float, default=0.1)
    ap.add_argument("--rebalance", type=float, default=2.0)
    ap.add_argument("--skew", type=float, default=1.25)
    ap.add_argument("--crowd", type=float, default=0.25)
    ap.add_argument("--log")
    argv = sys.argv[1:]
    cut = argv.index("--") if "--" in argv else len(argv)
    a = ap.parse_args(argv[:cut])
    a.cmd = argv[cut + 1:]
    cpus = [int(c) for c in a.cpus.split(",")] if a.cpus else bench_cpus()
    log = open(a.log, "a") if a.log else sys.stderr
    stop = []
    if not a.unit:
        signal.signal(signal.SIGTERM, lambda *_: stop.append(1))
        s = Spreader(a.pid, cpus, log)
        s.run(lambda: stop or not os.path.exists(f"/proc/{a.pid}"), a)
        return 0
    cmd = a.cmd
    if not cmd:
        ap.error("--unit needs -- CMD")
    import ctypes
    ctypes.CDLL(None, use_errno=True).prctl(PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0)
    child = subprocess.Popen(cmd)
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, lambda n, _f: child.send_signal(n))
    s = Spreader(os.getpid(), cpus, log)
    s.run(lambda: reap_orphans(child) or child.poll() is not None, a)
    reap_orphans(child)
    return child.returncode if child.returncode >= 0 else 128 - child.returncode


def reap_orphans(child):
    """Reaps the orphans reparented here that have ended (a server a ctl
    script started and a later step stopped), so none stays a zombie that
    `kill -0` still finds; CMD itself is left to Popen."""
    while True:
        try:
            info = os.waitid(os.P_ALL, 0, os.WEXITED | os.WNOHANG | os.WNOWAIT)
        except ChildProcessError:
            return False
        if info is None or info.si_pid == child.pid:
            return False
        try:
            os.waitpid(info.si_pid, 0)
        except ChildProcessError:
            return False


if __name__ == "__main__":
    sys.exit(main())
