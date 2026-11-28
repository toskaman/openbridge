"""The hardware bench finds controls by their text on the phone and reads the result line (logic only, no phone)."""
import tempfile
import unittest

from dev import companion_bench as B

DUMP = ('<hierarchy><node index="0" text="" bounds="[0,0][1080,2400]">'
        '<node text="Vol +" class="android.widget.Button" bounds="[99,1100][530,1230]"/>'
        '<node text="Vol + : fait" bounds="[90,1500][700,1550]"/>'
        '<node text="Tom &amp; Jerry" bounds="[0,10][100,12]"/></node></hierarchy>')


class Parsing(unittest.TestCase):
    def bench(self):
        b = B.Bench('SERIAL1234', out=tempfile.mkdtemp())
        b.sh = lambda *a, **k: DUMP if a[:2] == ('exec-out', 'cat') else ''
        return b

    def test_nodes_and_find(self):
        b = self.bench()
        texts = [t for t, _, _ in b.nodes()]
        self.assertEqual(texts, ['Vol +', 'Vol + : fait', 'Tom & Jerry'])
        self.assertEqual(b.find('Vol +'), (314, 1165))
        self.assertIsNone(b.find('Tom & Jerry', scrolls=0))        # 2 px tall: not a pressable control
        self.assertIsNone(b.find('Missing', scrolls=0))

    def test_report_keeps_only_the_serial_suffix(self):
        self.assertEqual(self.bench().report['serial_suffix'], '1234')


if __name__ == '__main__':
    unittest.main()
