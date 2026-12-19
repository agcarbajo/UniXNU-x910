from pathlib import Path
import json
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from x910_catalog_setup import activity_match, compare, setup_reference


def config(n):
    return {"state": "finished_value", "reference": {"peer": 1, "endpoint": n}}


class SetupComparisonTests(unittest.TestCase):
    def test_require_both_profiles_in_one_report(self):
        for other in (0, 3, 65, True, None):
            self.assertIsNone(setup_reference({"token-setup": config(2), "mescal-setup": config(other)}))
        self.assertEqual(compare({})["activities"], [])

    def test_unrelated_records_do_not_supply_a_literal_match(self):
        forms = [{"endpoint": 1, "peer": 1, "punctuation_candidate": 2},
                 {"endpoint": 2, "peer": 1, "punctuation_candidate": 0},
                 {"endpoint": 3, "peer": 2, "punctuation_candidate": 2}]
        for labels, expected in (([1], "punctuation"), ([1, 2], "literal"), ([3], "other"),
                                 ([1, 3], "ambiguous"), ([4], "unavailable"), ([], "unavailable")):
            self.assertEqual(activity_match(labels, forms, (1, 2)), expected)
        forms.append({"endpoint": 1, "peer": 1, "punctuation_candidate": 0})
        self.assertEqual(activity_match([1], forms, (1, 2)), "ambiguous")

    def test_scope_by_process_status_and_capture(self):
        report = {"configuration": {"token-setup": config(2), "mescal-setup": config(2)}}
        rows = [{"process": process, "status": status, "same_activity_itunes_endpoints": [2]}
                for process, status in (("Music", 500), ("AppStore", 401), ("PRIVATE", 500))]
        trace = {"catalog_error_timeline": rows, "query_ok": True, "catalog_endpoint_forms": {
            "AppStore": {"500": [{"endpoint": 2, "peer": 1}]},
            "Music": {"401": [{"endpoint": 2, "peer": 1}]}}}
        report["music"] = {"trace": trace}
        report["detail"] = {"trace": dict(trace, query_ok=False)}
        result = compare(report)
        self.assertNotIn("PRIVATE", json.dumps(result))
        self.assertEqual(result["activities"], [
            {"capture": "music", "process": "Music", "setup_match": "unavailable"}])
