#!/usr/bin/env python3
"""Where a run ran, for its manifest. The provider, the instance type or
server model, the region, and the hardware and system the numbers depend
on.

    python3 hosts/collect.py [--label] [--path DIR]
    python3 hosts/collect.py --cmdline

prints the record as JSON, or with --label the one line the reports show,
such as "Hetzner dedicated, VENDOR BOARD board, CPU MODEL 16c, 128 GB,
2x NVMe" or "AWS INSTANCE_TYPE, CPU MODEL 8c, 64 GB, NVMe". --cmdline
prints the kernel command line without the parameters that name the
machine.

The provider comes from each cloud's metadata service, asked in parallel
with a timeout of about one second each, and else from the firmware's
system vendor and product, and on a dedicated server from the files its
provider's installer left. Only a short list of fields is taken from a
metadata answer, and the answer itself is never kept. Of a marker file
only whether it exists or names the provider's mirror is read. Nothing that names
or locates the machine is recorded. No host name, address, MAC, serial,
UUID, machine id, instance id, account or project id. Every value passes
through scrub() before it is returned, as a second guard. The plan may
override provider, model and region.
"""
import concurrent.futures
import ipaddress
import json
import os
import re
import subprocess
import sys
import urllib.request

TIMEOUT = 1.0
UUID = re.compile(r'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}')
IPV4 = re.compile(r'(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])')
# Anything with two colons among hex digits is a candidate, and it goes when
# it parses as an IPv6 address.
IPV6 = re.compile(r'(?<![\w:.])[0-9a-fA-F:]*:[0-9a-fA-F]*:[0-9a-fA-F:.]*(?![\w:])')
MAC = re.compile(r'(?<![\w:])(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}(?![\w:])')
# Firmware strings that say nothing.
EMPTY = re.compile(r'^(|none|n/?a|not specified|not applicable|to be filled.*|default string|system product name|'
                   r'system manufacturer|o\.e\.m\.|oem|unknown|0+)$', re.I)


def scrub(v):
    """Remove anything shaped like a UUID, an address or a MAC from a value."""
    if isinstance(v, dict):
        return {k: scrub(x) for k, x in v.items()}
    if isinstance(v, list):
        return [scrub(x) for x in v]
    if isinstance(v, str):
        for p in (UUID, MAC, IPV4):
            v = p.sub('[removed]', v)
        v = IPV6.sub(lambda m: '[removed]' if is_ipv6(m.group(0)) else m.group(0), v)
    return v


def is_ipv6(s):
    try:
        ipaddress.IPv6Address(s.split('%')[0])
    except ValueError:
        return False
    return True


def read(p):
    try:
        with open(p, errors='replace') as f:
            return f.read().strip()
    except OSError:
        return None


def run(*cmd):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=10, env=dict(os.environ, LC_ALL='C'))
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else None


def meaningful(s):
    s = ' '.join(s.split()) if s else s
    return s if s and not EMPTY.match(s) else None


# --- the metadata services ------------------------------------------------
# Each probe returns only provider, instance type and region or zone, or
# None. Proxies are bypassed, as the services answer on the local link.

OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def http(url, headers=None, method='GET'):
    req = urllib.request.Request(url, headers=headers or {}, method=method)
    with OPENER.open(req, timeout=TIMEOUT) as r:
        return r.read(4096).decode(errors='replace').strip()


def last(path):
    """The last part of a path such as projects/N/zones/Z, so no project id is kept."""
    return path.rsplit('/', 1)[-1] if path else None


def aws():
    tok = http('http://169.254.169.254/latest/api/token', {'X-aws-ec2-metadata-token-ttl-seconds': '60'}, 'PUT')
    h = {'X-aws-ec2-metadata-token': tok}
    return {'provider': 'AWS', 'instance_type': http('http://169.254.169.254/latest/meta-data/instance-type', h),
            'zone': http('http://169.254.169.254/latest/meta-data/placement/availability-zone', h)}


def gcp():
    h = {'Metadata-Flavor': 'Google'}
    base = 'http://metadata.google.internal/computeMetadata/v1/instance/'
    return {'provider': 'Google Cloud', 'instance_type': last(http(base + 'machine-type', h)), 'zone': last(http(base + 'zone', h))}


def azure():
    h = {'Metadata': 'true'}
    base = 'http://169.254.169.254/metadata/instance/compute/%s?api-version=2021-02-01&format=text'
    return {'provider': 'Azure', 'instance_type': http(base % 'vmSize', h), 'region': http(base % 'location', h)}


def hetzner_cloud():
    out = {'provider': 'Hetzner Cloud'}
    for l in http('http://169.254.169.254/hetzner/v1/metadata').splitlines():
        k, _, v = l.partition(':')
        if k.strip() == 'region':
            out['region'] = v.strip()
        elif k.strip() == 'availability-zone':
            out['zone'] = v.strip()
    if len(out) == 1:
        raise ValueError('not a Hetzner Cloud answer')
    return out


def cloud():
    probes = (aws, gcp, azure, hetzner_cloud)
    ex = concurrent.futures.ThreadPoolExecutor(len(probes))
    futs = [ex.submit(p) for p in probes]
    found = None
    for f in futs:
        try:
            r = f.result(timeout=3 * TIMEOUT + 1)
        except Exception:  # no such service here, or it timed out
            continue
        if found is None and (r.get('instance_type') or r.get('region') or r.get('zone')):
            found = r
    ex.shutdown(wait=False, cancel_futures=True)
    return found


# --- the hardware and system ----------------------------------------------

def dmi(key, dmidecode_key):
    v = read('/sys/class/dmi/id/' + key)
    if v is None and os.geteuid() == 0:
        v = (run('dmidecode', '-s', dmidecode_key) or '').strip()
    return meaningful(v)


def cpu():
    lc = {}
    for l in (run('lscpu') or '').splitlines():
        k, _, v = l.partition(':')
        lc[k.strip()] = v.strip()
    n = lambda k: int(lc[k]) if lc.get(k, '').isdigit() else None
    sockets, cores, tpc = n('Socket(s)'), n('Core(s) per socket'), n('Thread(s) per core')
    smt = read('/sys/devices/system/cpu/smt/active')
    base = read('/sys/devices/system/cpu/cpu0/cpufreq/base_frequency')
    mx = lc.get('CPU max MHz')
    return {'model': lc.get('Model name'), 'sockets': sockets,
            'cores': sockets * cores if sockets and cores else None,
            'threads': n('CPU(s)'), 'threads_per_core': tpc,
            'smt': {'1': 'on', '0': 'off'}.get(smt, 'on' if tpc and tpc > 1 else 'off' if tpc else None),
            'numa_nodes': n('NUMA node(s)'),
            'base_mhz': round(int(base) / 1000) if base and base.isdigit() else None,
            'max_mhz': round(float(mx)) if mx else None,
            'governor': read('/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor'),
            'hypervisor': lc.get('Hypervisor vendor'), 'virtualization_type': lc.get('Virtualization type')}


def memory():
    kb = {}
    for l in (read('/proc/meminfo') or '').splitlines():
        p = l.split()
        if len(p) >= 2 and p[1].isdigit():
            kb[p[0].rstrip(':')] = int(p[1])
    out = {'ram_gb': round(kb.get('MemTotal', 0) / 2**20), 'swap_gb': round(kb.get('SwapTotal', 0) / 2**20, 1),
           'hugepages_reserved': kb.get('HugePages_Total'), 'hugepage_kb': kb.get('Hugepagesize')}
    speeds = []
    if os.geteuid() == 0:
        for l in (run('dmidecode', '-t', 'memory') or '').splitlines():
            m = re.match(r'\s*Configured Memory Speed:\s*(\d+)\s*(MT/s|MHz)', l) or re.match(r'\s*Speed:\s*(\d+)\s*(MT/s|MHz)', l)
            if m:
                speeds.append('%s %s' % m.groups())
    if speeds:
        out['ram_speed'] = max(set(speeds), key=speeds.count)
    else:
        out['ram_speed_note'] = 'not read, as the memory speed needs dmidecode as root'
    return out


def disks():
    out = []
    for d in sorted(os.listdir('/sys/block')):
        if re.match(r'^(loop|ram|zram|dm-|md|sr|fd|nbd)', d):
            continue
        b = '/sys/block/' + d
        sectors = read(b + '/size')
        if not sectors or not sectors.isdigit() or int(sectors) == 0:
            continue
        rot = read(b + '/queue/rotational')
        kind = 'NVMe' if d.startswith('nvme') else ('HDD' if rot == '1' else 'SSD')
        out.append({'device': d, 'model': meaningful(read(b + '/device/model')), 'size_gb': round(int(sectors) * 512 / 1e9),
                    'kind': kind, 'rotational': rot == '1'})
    return out


def raid():
    out = []
    for l in (read('/proc/mdstat') or '').splitlines():
        m = re.match(r'^(md\S*)\s*:\s*\S+\s+(raid\d+|linear)\s+(.*)$', l)
        if m:
            out.append({'array': m.group(1), 'level': m.group(2).upper(), 'members': len(re.findall(r'\S+\[\d+\]', m.group(3)))})
    return out


def mount(path):
    """The file system and mount options of the mount that holds path, the
    same rule for the host record and mon.sh's manifest."""
    r = run('findmnt', '-no', 'FSTYPE,OPTIONS', '-T', path)
    if not r:
        return None
    fs, _, opts = r.strip().partition(' ')
    return {'path_fs': fs, 'mount_options': mount_options(opts)}


def mount_options(opts):
    """Mount options without those that name a server or an address, as
    network mounts do, or a device by id."""
    keep = [o for o in opts.strip().split(',') if not re.match(r'^(addr|clientaddr|mountaddr|server|host|source|uuid|label)=', o, re.I)
            and not IPV4.search(o) and not UUID.search(o)]
    return ','.join(keep)


# Kernel parameters that name a disk, an address, a host or a network root.
# The kernel parameters that tune what a benchmark measures, the only ones
# the command line keeps. Any other may name the machine, its disks or its
# network (root=, ip=, systemd.hostname=, rd.lvm.vg=, BOOTIF= and so on),
# so it is dropped, whatever it is.
CMDLINE_KEEP = {
    'isolcpus', 'nohz', 'nohz_full', 'rcu_nocbs', 'rcu_nocb_poll', 'irqaffinity', 'skew_tick', 'nosoftlockup',
    'mitigations', 'nosmt', 'pti', 'nopti', 'spectre_v2', 'nospectre_v1', 'nospectre_v2', 'spec_store_bypass_disable',
    'mds', 'tsx', 'tsx_async_abort', 'l1tf', 'retbleed', 'srbds',
    'transparent_hugepage', 'hugepages', 'hugepagesz', 'default_hugepagesz', 'numa_balancing',
    'intel_pstate', 'amd_pstate', 'cpufreq.default_governor', 'intel_idle.max_cstate', 'processor.max_cstate', 'idle',
    'iommu', 'intel_iommu', 'amd_iommu', 'preempt', 'threadirqs', 'clocksource', 'tsc', 'elevator', 'audit',
    'nvme_core.io_timeout', 'nvme_core.default_ps_max_latency_us', 'pcie_aspm', 'quiet', 'splash', 'ro', 'rw',
}


def cmdline(text=None):
    """The kernel command line, its tuning parameters alone (CMDLINE_KEEP),
    the same rule for the host record and mon.sh's manifest."""
    toks = (read('/proc/cmdline') if text is None else text or '').split()
    return ' '.join(t for t in toks if t.split('=', 1)[0] in CMDLINE_KEEP and not UUID.search(t))


def distro():
    for l in (read('/etc/os-release') or '').splitlines():
        if l.startswith('PRETTY_NAME='):
            return l.split('=', 1)[1].strip('"')
    return None


def thp():
    v = read('/sys/kernel/mm/transparent_hugepage/enabled') or ''
    m = re.search(r'\[(\w+)\]', v)
    return m.group(1) if m else None


def virt():
    v = (run('systemd-detect-virt') or '').strip()
    return v or 'none'


# Firmware vendors as people name them.
VENDORS = {'asustek computer inc.': 'ASUS', 'asustek computer inc': 'ASUS', 'micro-star international co., ltd.': 'MSI',
           'gigabyte technology co., ltd.': 'Gigabyte', 'giga computing': 'Gigabyte', 'supermicro': 'Supermicro',
           'dell inc.': 'Dell', 'hpe': 'HPE', 'hewlett packard enterprise': 'HPE', 'lenovo': 'Lenovo',
           'asrock': 'ASRock', 'asrockrack': 'ASRock Rack', 'fujitsu': 'Fujitsu', 'intel corporation': 'Intel'}

# Files that a provider's installer leaves on its dedicated servers. Only
# whether each exists, or whether it names the provider's mirror, is read.
# Hetzner's installimage writes /installimage.conf and its images
# /etc/hetzner-build, and they set its package mirror.
DEDICATED = (('Hetzner', ('/etc/hetzner-build', '/installimage.conf'),
              ('/etc/apt/sources.list', '/etc/apt/sources.list.d'), 'mirror.hetzner.com'),)


def vendor_name(v):
    return VENDORS.get(v.lower(), v) if v else v


def names(path, word):
    """Whether a file, or any file of a directory, holds word."""
    files = [os.path.join(path, f) for f in sorted(os.listdir(path))] if os.path.isdir(path) else [path]
    return any(word in (read(f) or '') for f in files)


def dedicated():
    """The provider of a dedicated server, by what its installer left."""
    for name, marks, sources, mirror in DEDICATED:
        if any(os.path.exists(m) for m in marks) or any(os.path.exists(x) and names(x, mirror) for x in sources):
            return name
    return None


def model():
    """The server model the firmware gives, or its board when the system
    product is left blank, as on servers built from a board."""
    vendor, product = dmi('sys_vendor', 'system-manufacturer'), dmi('product_name', 'system-product-name')
    if product:
        return vendor, ' '.join(x for x in (vendor_name(vendor), product) if x)
    bv, board = dmi('board_vendor', 'baseboard-manufacturer'), dmi('board_name', 'baseboard-product-name')
    if board:
        return vendor or bv, '%s board' % ' '.join(x for x in (vendor_name(bv), board) if x)
    return vendor, None


def collect(override=None, path=None):
    """The host record. override may set provider, model (or
    instance_type) and region, which then win over what was found. Each is
    needed only where nothing on the machine says it, such as the product
    line a provider sells a dedicated server under."""
    info = {}
    c = cloud()
    vendor, server = model()
    v = virt()
    d = None if c else dedicated()
    if c:
        info.update({k: x for k, x in c.items() if x})
    elif d:
        info['provider'] = '%s dedicated' % d if v == 'none' else d
    elif vendor and 'hetzner' in vendor.lower():
        info['provider'] = 'Hetzner'
    else:
        info['provider'] = 'bare metal' if v == 'none' else 'unknown'
    info['system_vendor'], info['server_model'] = vendor, server
    info['cpu'] = cpu()
    info['memory'] = memory()
    info['disks'] = disks()
    info['raid'] = raid()
    if path:
        info['filesystem'] = mount(path)
    info.update({'kernel': os.uname().release, 'distro': distro(), 'thp': thp(), 'virtualization': v, 'cmdline': cmdline()})
    for k, x in (override or {}).items():
        if x in (None, ''):
            continue
        if k == 'model':
            k = 'instance_type' if 'instance_type' in info else 'server_model'
        info[k] = x
    return scrub(info)


def short_cpu(m):
    if not m:
        return None
    m = re.sub(r'\((R|TM|tm|r)\)', '', m)
    m = re.sub(r'@.*$', '', m)
    m = re.sub(r'\b(CPU|Processor|\d+-Core|\d+th Gen|\d+rd Gen|\d+nd Gen|\d+st Gen)\b', '', m)
    return ' '.join(m.split())


def label(info):
    """One line for plots and SETTINGS.md."""
    parts = []
    prov = info.get('provider') if info.get('provider') not in ('bare metal', 'unknown') else None
    mod = info.get('instance_type') or info.get('server_model')
    # A board is a part, not the provider's product, so it stands apart.
    where = (', ' if mod and mod.endswith(' board') else ' ').join(x for x in (prov, mod) if x)
    if where:
        parts.append(where)
    c = info.get('cpu') or {}
    if c.get('model'):
        cores = c.get('cores')
        socks = c.get('sockets') or 1
        parts.append('%s%s%s' % ('%dx ' % socks if socks > 1 else '', short_cpu(c['model']), ' %dc' % cores if cores else ''))
    ram = (info.get('memory') or {}).get('ram_gb')
    if ram:
        parts.append('%d GB' % ram)
    ds = info.get('disks') or []
    if ds:
        kinds = {}
        for d in ds:
            kinds[d['kind']] = kinds.get(d['kind'], 0) + 1
        dl = ', '.join('%s%s' % ('%dx ' % n if n > 1 else '', k) for k, n in sorted(kinds.items()))
        levels = sorted({r['level'] for r in info.get('raid') or []})
        parts.append(dl + (' ' + '/'.join(levels) if levels else ''))
    return ', '.join(parts) or 'unknown host'


def main(argv):
    if '--cmdline' in argv:
        print(scrub(cmdline()))
        return
    if '--mount' in argv:
        m = mount(argv[argv.index('--mount') + 1]) or {}
        print(scrub('%s %s' % (m.get('path_fs', ''), m.get('mount_options', ''))).strip())
        return
    path = argv[argv.index('--path') + 1] if '--path' in argv else None
    info = collect(path=path)
    print(label(info) if '--label' in argv else json.dumps(info, indent=2, sort_keys=True))


if __name__ == '__main__':
    main(sys.argv[1:])
