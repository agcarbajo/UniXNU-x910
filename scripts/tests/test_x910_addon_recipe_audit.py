#!/usr/bin/env python3
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from x910_addon_recipe_audit import packer_summary,json_shape


class PackerRecipeTests(unittest.TestCase):
    def test_relevant_functions_only(self):
        with tempfile.TemporaryDirectory() as d:
            file=Path(d)/"packer.py"
            file.write_text("def build_trustcache():\n    return 'private-seed-NOT_EXPORT'\n"
                            "def ordinary():\n    return 123\n")
            data=packer_summary(file)
        self.assertEqual(data["parse"],"COMPLETE")
        self.assertEqual([f["function"] for f in data["relevant_functions"]],
                         ["build_trustcache"])
        self.assertNotIn("NOT_EXPORT",str(data))

    def test_shape_drops_secret_values_and_fields(self):
        out=json_shape({"token":"SECRET","safe":{"inputs":["SECRET"]},
                        "deviceIdentifier":"SECRET","count":5})
        self.assertNotIn("SECRET",str(out))
        self.assertNotIn("token",str(out))
        self.assertEqual(out["safe"]["inputs"]["count"],1)


if __name__=="__main__":
    unittest.main()
