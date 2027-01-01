"""Every text has a Ukrainian counterpart with the same blanks. Needs Node, else skipped."""
import ast
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

CENTER = Path(__file__).parents[1] / "center" / "jackfield"
blanks = lambda s: sorted(re.findall(r"\{\d\}", s))


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class Language(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run = subprocess.run(["node", "--input-type=module", "-e", f"import('{(CENTER / 'static/i18n.js').as_uri()}').then((m) => console.log(JSON.stringify(m.texts)))"],
                             capture_output=True, check=True, encoding="utf-8")
        cls.texts = json.loads(run.stdout)

    def test_blanks_match(self):
        for table in ("UK", "SERVER"):
            for english, ukrainian in self.texts[table].items():
                self.assertEqual(blanks(english), blanks(ukrainian), english)

    def test_page_texts_are_known(self):
        page = (CENTER / "static/app.js").read_text(encoding="utf-8")
        for text in re.findall(r'(?<![\w.])t\(("(?:[^"\\]|\\.)*")\)', page):
            self.assertIn(json.loads(text), self.texts["UK"])
        for text in re.findall(r'data-t="([^"]+)"', (CENTER / "static/index.html").read_text(encoding="utf-8")):
            self.assertIn(text, self.texts["UK"])

    def test_device_types_are_known(self):
        tree = ast.parse((CENTER / "ai.py").read_text(encoding="utf-8"))
        types = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign) and n.targets[0].id == "TYPES")
        self.assertEqual(set(types), set(self.texts["TYPES"]))

    def test_server_messages_are_known(self):
        shapes = [re.compile(re.sub(r"\\\{\d\\\}", ".+", re.escape(k)) + r"\Z", re.S) for k in self.texts["SERVER"]]
        for file in CENTER.glob("*.py"):
            for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
                if not (isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call) and node.exc.args):
                    continue
                arg = node.exc.args[0]
                if isinstance(arg, ast.JoinedStr):
                    text = "".join(v.value if isinstance(v, ast.Constant) else "start" for v in arg.values)
                elif isinstance(arg, ast.Constant):
                    text = arg.value
                else:
                    continue
                if text == "start: start":      # an error in the words of the AI provider
                    continue
                self.assertTrue(text in self.texts["UK"] or any(s.match(text) for s in shapes), f"{file.name}: {text}")
