"""The host record must not name or locate the machine. This runs the
collector on the machine at hand and fails if its host name, any of its
addresses or MACs, its machine id, or a firmware serial or UUID shows in
the record or the label. Values that need root to read are checked when
they can be read and skipped with a message otherwise."""
import json, os, re, socket, subprocess, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hosts import collect  # noqa: E402

UUID = re.compile(r'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}')
IPV4 = re.compile(r'(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])')
NOTHING = re.compile(r'^(|none|n/?a|not specified|not applicable|to be filled.*|default string|0+|unknown)$', re.I)


def read(p):
    try:
        with open(p) as f:
            return f.read().strip()
    except OSError:
        return None


def secrets():
    """Every identifying value of this machine, with what it is."""
    out = []
    h = socket.gethostname()
    out += [('host name', h), ('short host name', h.split('.')[0]), ('/etc/hostname', read('/etc/hostname'))]
    try:
        ip = subprocess.run(['ip', '-o', 'addr'], capture_output=True, text=True, timeout=10).stdout
    except OSError:
        ip = ''
    for l in ip.splitlines():
        p = l.split()
        if len(p) >= 4 and p[2] in ('inet', 'inet6'):
            out.append(('address', p[3].split('/')[0]))
    for d in os.listdir('/sys/class/net'):
        m = read('/sys/class/net/%s/address' % d)
        if m and m != '00:00:00:00:00:00':
            out.append(('MAC', m))
    out.append(('machine id', read('/etc/machine-id')))
    unread = []
    for k in ('system-serial-number', 'baseboard-serial-number', 'system-uuid', 'chassis-serial-number'):
        try:
            r = subprocess.run(['dmidecode', '-s', k], capture_output=True, text=True, timeout=10)
        except OSError:
            r = None
        if r is None or r.returncode != 0:
            unread.append(k)
            continue
        out.append((k, r.stdout.strip()))
    for f in ('product_serial', 'board_serial', 'chassis_serial', 'product_uuid'):
        v = read('/sys/class/dmi/id/' + f)
        if v is not None:
            out.append((f, v))
    if unread:
        print('test_hosts_redaction: dmidecode could not read %s (needs root), so they are not checked' % ', '.join(unread),
              file=sys.stderr)
    return [(k, v) for k, v in out if v and not NOTHING.match(v) and len(v) >= 3]


class Redaction(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        info = collect.collect(path=os.getcwd())
        cls.text = json.dumps(info, sort_keys=True) + '\n' + collect.label(info)

    def test_no_machine_values(self):
        for what, v in secrets():
            self.assertNotIn(v.lower(), self.text.lower(), 'the host record holds the %s' % what)

    def test_no_uuid_shapes(self):
        self.assertIsNone(UUID.search(self.text), 'the host record holds a UUID')

    def test_no_ipv4_shapes(self):
        self.assertIsNone(IPV4.search(self.text), 'the host record holds an IPv4 address')

    def test_cmdline_clean(self):
        info = json.loads(self.text.split('\n')[0])
        for t in info.get('cmdline', '').split():
            self.assertFalse(re.match(r'^(root|BOOT_IMAGE|resume)=', t), 'the kernel command line keeps ' + t)

    def test_scrub(self):
        s = collect.scrub({'a': ['10.1.2.3', 'fe80::1:2:3:4', 'aa:bb:cc:dd:ee:ff', '123e4567-e89b-12d3-a456-426614174000']})
        self.assertNotRegex(json.dumps(s), r'10\.1\.2\.3|fe80|aa:bb|123e4567')

    def test_label_one_line(self):
        self.assertNotIn('\n', self.text.split('\n', 1)[1])


if __name__ == '__main__':
    unittest.main()
