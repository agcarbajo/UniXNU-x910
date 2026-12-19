from datetime import datetime
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from x910_catalog_reference import Window, transport_event


def event(name, text, ms=0, pid=1111, net=False):
    if net:
        text = "Task <00112233-4455-6677-8899-AABBCCDDEEFF>.<4> " + text
    label = SimpleNamespace(subsystem="com.apple.CFNetwork") if net else None
    return SimpleNamespace(pid=pid, filename="/example/" + name, message=text,
                           timestamp=datetime.fromtimestamp(1791000000 + ms / 1000), label=label)


class ReferenceTests(unittest.TestCase):
    def test_compare_window_without_exporting_private_input(self):
        w = Window("music")
        w.feed(event("AppStore", "Token request encoding failed"))
        w.feed(event("Music", "Request Headers: Mescal Session Failure"))
        w.feed(event("itunescloudd", "summary for local {response_status=500, cache_hit=false}", net=True))
        w.feed(event("itunescloudd", "Mescal Session Failure PRIVATE_TOKEN", 5))
        w.feed(event("itunescloudd", "Token request encoding failed PRIVATE@example.com", 10))
        w.feed(event("Music", "summary for public {response_status=401, cache_hit=false}", 12, 4321, True))
        w.feed(event("Music", "finished with error [-999]", 13, 4321, True))
        report = w.result()
        self.assertEqual(report["processes_seen"], ["Music", "itunescloudd"])
        self.assertEqual([x.get("summary_ms", x.get("at_ms")) for x in report["catalog_error_timeline"]],
                         [0, 5, 10, 12])
        self.assertEqual(report["catalog_transport_tasks"]["Music"]["status_by_error"],
                         {"status=401 source=network code=-999": 1})
        for forbidden in ("PRIVATE", "00112233", "1111", "4321", "1791000000", "AppStore"):
            self.assertNotIn(forbidden, json.dumps(report))

    def test_cache_and_multiple_statuses_do_not_create_network_errors(self):
        self.assertIsNone(transport_event("summary for x {response_status=500, response_status=401, cache_hit=0}"))
        self.assertIsNone(transport_event("summary for x {response_status=500}"))
        w = Window("appstore")
        w.feed(event("AppStore", "summary for x {response_status=500, cache_hit=1}", net=True))
        self.assertEqual(w.result()["catalog_error_timeline"], [])
        self.assertEqual(w.result()["catalog_transport_tasks"]["AppStore"]["cache_hit"], 1)

    def test_do_not_join_after_a_process_restart(self):
        w = Window("music")
        w.feed(event("Music", "Mescal session failure"))
        w.feed(event("Music", "summary for x {response_status=500, cache_hit=0}", pid=7777, net=True))
        result = w.result()
        self.assertEqual(result["excluded_after_restart"], ["Music"])
        self.assertFalse(result["target_process_observed"])
        self.assertEqual(result["catalog_error_timeline"], [])
        self.assertEqual(result["catalog_transport_tasks"], {})


if __name__ == "__main__":
    unittest.main()
