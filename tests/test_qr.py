"""The QR code for pairing, compared with codes that a QR reader has read correctly. Needs Node, else skipped."""
import hashlib
import json
import shutil
import subprocess
import unittest
from pathlib import Path

CODE = (Path(__file__).parents[1] / "center/jackfield/static/qr.js").as_uri()
KNOWN = {"HI": "ab471e9a17b9b036", "https://mac.example.ts.net:8790/#pair=ABCD-EFGH": "dbc5906248af3026", "y" * 100: "20438d35df9144a7", "z" * 134: "131a4f466da29a28"}


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class QR(unittest.TestCase):
    def test_known_codes(self):
        run = subprocess.run(["node", "--input-type=module", "-e", f"import('{CODE}').then((m) => console.log(JSON.stringify({json.dumps(list(KNOWN))}.map((t) => m.qr(t).map((r) => r.map(Number).join('')).join('\\n')))))"],
                             capture_output=True, check=True, encoding="utf-8")
        for (text, known), code in zip(KNOWN.items(), json.loads(run.stdout)):
            self.assertEqual(hashlib.sha256(code.encode()).hexdigest()[:16], known, text)


if __name__ == "__main__":
    unittest.main()
