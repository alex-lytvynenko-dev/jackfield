"""The map: no cable missing, behind a box or on the same path as another. Needs Node, else skipped."""
import json
import pathlib
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class Map(unittest.TestCase):
    def test_cables_stay_apart(self):
        maps = json.loads(subprocess.run(["node", pathlib.Path(__file__).with_name("map_check.mjs")], capture_output=True, check=True, encoding="utf-8").stdout)
        for name, m in maps.items():
            self.assertEqual(m["faults"], [], name)
        for name in ("ring", "more"):
            self.assertEqual(maps[name]["crossings"], 0, name)
            self.assertEqual(maps[name]["at"]["dn"]["y"], maps[name]["at"]["tik"]["y"], "a switch at the far end of a ring stands beside the router")
