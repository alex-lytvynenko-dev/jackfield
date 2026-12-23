"""The PDF export, with the browser that is installed. Skipped without one."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "center"))
from jackfield import pdf          # noqa: E402

try:
    BROWSER = pdf.find_browser()
except ValueError:
    BROWSER = None
SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100"><text x="9" y="30">Принтер</text></svg>'


class Pdf(unittest.TestCase):
    @unittest.skipUnless(BROWSER, "no browser")
    def test_one_page(self):
        data = pdf.make(SVG, "Bar & <b>grill</b>", "today", True)
        self.assertTrue(data.startswith(b"%PDF"))
        self.assertEqual(data.count(b"/Type /Page\n") + data.count(b"/Type /Page "), 1)

    def test_only_a_map(self):
        with self.assertRaises(ValueError):
            pdf.make("<script>", "a", "b", True)
