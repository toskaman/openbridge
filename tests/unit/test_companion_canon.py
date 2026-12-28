"""The Companion (Java) and the PC (Python) sign the same bytes: canonical JSON must match exactly."""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

JAVA = Path(__file__).resolve().parents[2] / 'companion/android/src/fr/openbridge/companion'

# The parts of Android's org.json that Canon.java uses.
STUBS = {
    'org/json/JSONObject.java': '''package org.json;
public class JSONObject {
    public static final Object NULL = new Object();
    private final java.util.LinkedHashMap<String, Object> m = new java.util.LinkedHashMap<>();
    public JSONObject put(String k, Object v) { m.put(k, v); return this; }
    public java.util.Iterator<String> keys() { return m.keySet().iterator(); }
    public Object opt(String k) { return m.get(k); }
}''',
    'org/json/JSONArray.java': '''package org.json;
public class JSONArray {
    private final java.util.ArrayList<Object> l = new java.util.ArrayList<>();
    public JSONArray put(Object v) { l.add(v); return this; }
    public int length() { return l.size(); }
    public Object opt(int i) { return l.get(i); }
}''',
    'fr/openbridge/companion/CanonVector.java': '''package fr.openbridge.companion;
import org.json.*;
public class CanonVector {
    public static void main(String[] a) {
        StringBuilder ascii = new StringBuilder();
        for (char c = 0; c < 0x100; c++) ascii.append(c);
        System.out.println(Canon.of(new JSONObject()
            .put("text", ascii.toString())
            .put("k" + (char) 0x7f, "a" + (char) 0x7f + "b")
            .put("wide", new String(Character.toChars(0x1F4A1)) + (char) 0x2028)
            .put("list", new JSONArray().put(1).put(true).put(JSONObject.NULL).put(-7L))));
    }
}''',
}
VECTOR = {'text': ''.join(map(chr, range(0x100))), 'k\x7f': 'a\x7fb', 'wide': '\U0001F4A1\u2028',
          'list': [1, True, None, -7]}


class CompanionSourceTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which('javac') and shutil.which('java'), 'no JDK here')
    def test_java_and_python_canonical_json_are_identical(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, source in STUBS.items():
                path = Path(tmp, name)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(source, encoding='utf-8')
            subprocess.run(['javac', '-d', tmp, *(str(Path(tmp, n)) for n in STUBS), str(JAVA / 'Canon.java')],
                           check=True, capture_output=True, timeout=120)
            out = subprocess.run(['java', '-cp', tmp, 'fr.openbridge.companion.CanonVector'],
                                 check=True, capture_output=True, timeout=60).stdout.decode('ascii').strip()
        # Same call as relay.sign() in src/fabric/relay.py
        self.assertEqual(out, json.dumps(VECTOR, sort_keys=True, separators=(',', ':')))

    def test_del_is_escaped_like_python_does(self):
        self.assertEqual(json.dumps('\x7f'), '"\\u007f"')
        source = (JAVA / 'Canon.java').read_text(encoding='utf-8')
        self.assertIn('if (c < 0x20 || c > 0x7e)', source)
        self.assertNotIn('0x7f', source)

    def test_certificate_pin_asks_android_8_for_the_signatures_it_reads(self):
        source = (JAVA / 'SelfUpdater.java').read_text(encoding='utf-8')
        body = source.split('private static boolean certPinOk', 1)[1].split('private static String signerSha256', 1)[0]
        flags = re.search(r'int flags = Build\.VERSION\.SDK_INT >= 28\s*\?\s*[\w.]*GET_SIGNING_CERTIFICATES\s*:\s*[\w.]*GET_SIGNATURES;', body)
        self.assertIsNotNone(flags)
        self.assertEqual(len(re.findall(r', flags\)', body)), 2)


if __name__ == '__main__':
    unittest.main()
