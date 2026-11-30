"""The provider and model the host collector finds, on a made-up machine.
The firmware, the marker files and the services are replaced, so this
runs the same anywhere."""
import os, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hosts import collect  # noqa: E402

# A board whose firmware names no product, of a vendor whose name is
# shortened, as many dedicated servers are.
BOARD = {'sys_vendor': 'Micro-Star International Co., Ltd.', 'product_name': 'System Product Name',
         'board_vendor': 'Micro-Star International Co., Ltd.', 'board_name': 'BOARD-1'}


def fake(firmware, files=(), virt='none'):
    """Patch the firmware fields, the files present and the virtualization."""
    real = os.path.exists
    return [mock.patch.object(collect, 'dmi', lambda k, _: collect.meaningful(firmware.get(k))),
            mock.patch.object(collect, 'cloud', lambda: None),
            mock.patch.object(collect, 'virt', lambda: virt),
            mock.patch.object(collect.os.path, 'exists', lambda p: p in files or (p.startswith(tempfile.gettempdir()) and real(p)))]


class Detect(unittest.TestCase):
    def collect(self, firmware, files=(), virt='none', override=None):
        ps = fake(firmware, files, virt)
        for p in ps:
            p.start()
        try:
            return collect.collect(override=override)
        finally:
            for p in reversed(ps):
                p.stop()

    def test_hetzner_dedicated_by_marker(self):
        info = self.collect(BOARD, files=('/etc/hetzner-build',))
        self.assertEqual(info['provider'], 'Hetzner dedicated')
        self.assertEqual(info['server_model'], 'MSI BOARD-1 board')
        self.assertTrue(collect.label(info).startswith('Hetzner dedicated, MSI BOARD-1 board, '))

    def test_hetzner_by_mirror(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, 'hetzner.sources')
            with open(src, 'w') as f:
                f.write('URIs: http://mirror.hetzner.com/ubuntu/packages\n')
            with mock.patch.object(collect, 'DEDICATED', (('Hetzner', (), (d,), 'mirror.hetzner.com'),)):
                info = self.collect(BOARD)
        self.assertEqual(info['provider'], 'Hetzner dedicated')

    def test_plain_machine(self):
        info = self.collect({'sys_vendor': 'Example Inc.', 'product_name': 'Server 1'})
        self.assertEqual(info['provider'], 'bare metal')
        self.assertEqual(info['server_model'], 'Example Inc. Server 1')
        self.assertTrue(collect.label(info).startswith('Example Inc. Server 1, '))

    def test_override_names_the_product_line(self):
        info = self.collect(BOARD, files=('/installimage.conf',), override={'model': 'MODEL-1'})
        self.assertTrue(collect.label(info).startswith('Hetzner dedicated MODEL-1, '))


if __name__ == '__main__':
    unittest.main()
