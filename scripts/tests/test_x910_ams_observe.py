#!/usr/bin/env python3
"""Parser regression: do not leak Apple service URLs, tokens or account text."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from x910_ams_observe import catalog_reference, compare_catalog_build, media_profile_regions, sanitized_oslog, springboard_readiness


class ParseOnly(unittest.TestCase):
    def test_literal_and_punctuation_are_distinct(self):
        prefix = ("X910HELPER 1791000002.0 catalogstatus process=Music service=itunes status=500 "
                  "route=other origin=other endpoint=2 published_origin=0 published_path=0 activity=1 parent=3 ")
        line = prefix + "peer=1 punctuation_candidate=3"
        source = "\n".join([line, line, prefix + "peer=1 punctuation_candidate=0",
                            line + " PRIVATE", prefix + "peer=65 punctuation_candidate=3"])
        record = sanitized_oslog(source)
        self.assertEqual(record["catalog_endpoint_forms"], {"Music": {"500": [
            {"endpoint": 2, "peer": 1, "punctuation_candidate": 0},
            {"endpoint": 2, "peer": 1, "punctuation_candidate": 3}]}})
        self.assertEqual(record["catalog_endpoint_counts"]["Music"]["itunes"]["other:2"]["500"], 3)
        self.assertNotIn("PRIVATE", json.dumps(record))

    def test_configuration_reference_needs_completed_read(self):
        prefix = "X910HELPER 1791000002.0 amsbag "
        ok = prefix + "phase=finished_value active=0 elapsed=1.0 value=1 error=0 domain=none code=0\n"
        ref = prefix + "reference peer=1 endpoint=64"
        self.assertEqual(catalog_reference(ok + ref), {"peer": 1, "endpoint": 64})
        for bad in (None, ref, ok, ok + ref + "\n" + ref, ok + ref + " PRIVATE",
                    ok + ref.replace("64", "65"), ok.replace("active=0", "active=1") + ref):
            self.assertIsNone(catalog_reference(bad))

    def test_springboard_timeout_is_not_an_unlocked_screen(self):
        prefix = "X910HELPER 1791000002.0 waitready -> locked "
        self.assertEqual(springboard_readiness(prefix + "0 after 9 s (SpringBoard does not answer)\n"),
                         "unresponsive")
        self.assertEqual(springboard_readiness(prefix + "0 after 9 s\n"), "unlocked")
        self.assertEqual(springboard_readiness(prefix + "1 after 3 s\n"), "locked")
        self.assertEqual(springboard_readiness(None), "unavailable")
        self.assertEqual(springboard_readiness(prefix + "0 after 9 s (unknown)"), "unavailable")
        self.assertEqual(springboard_readiness((prefix + "1 after 3 s\n") * 2), "unavailable")

    def test_music_local_storefront_is_not_a_storekit_result(self):
        source = "\n".join("X910HELPER 1791000002.0 " + item for item in (
            "storetrace process=itunescloudd stage=local_storefront_absent event_us=1791000000100000 activity=9 parent=7",
            "storetrace process=Music stage=storefront_absent",
            "storetrace process=musicd stage=local_storefront_absent PRIVATE",
        ))
        result = sanitized_oslog(source)
        self.assertEqual(result["store_stage_counts"], {
            "itunescloudd": {"local_storefront_absent": 1}, "Music": {"storefront_absent": 1}})
        self.assertEqual(result["catalog_error_timeline"], [
            {"process": "itunescloudd", "first_failure": "local_storefront_absent", "at_ms": 0.0}])
        self.assertNotIn("PRIVATE", json.dumps(result))

    def test_compare_catalog_build_redacts_and_requires_a_complete_reference(self):
        labels = ("appstore_binary", "appstore_info", "appstore_resources",
                  "music_binary", "music_info", "music_resources", "cache_index", "cache_uuid_sha256")
        reference = dict.fromkeys(labels, "a" * 64)
        prefix = "X910HELPER 1791000002.0 catalog_build item="
        text = "\n".join(prefix + item for item in (
            "appstore_binary sha256=" + "a" * 64, "music_binary sha256=" + "b" * 64,
            "music_info sha256=unavailable", "cache_index sha256=" + "a" * 64,
            "cache_index sha256=" + "b" * 64, "PRIVATE sha256=" + "a" * 64,
        ))
        result = compare_catalog_build(text, reference)
        self.assertEqual(result["appstore_binary"], "match")
        self.assertEqual(result["music_binary"], "mismatch")
        self.assertEqual(result["cache_index"], "ambiguous")
        self.assertEqual(result["cache_uuid_sha256"], "unavailable")
        self.assertEqual(result["music_info"], "unavailable")
        self.assertNotIn("PRIVATE", json.dumps(result))
        self.assertNotIn("a" * 64, json.dumps(result))
        with self.assertRaises(ValueError):
            compare_catalog_build(text, {})

    def test_storefront_timing_includes_daemon_without_merging_app_events(self):
        prefix = "X910HELPER 1791000002.0 "
        source = "\n".join(prefix + item for item in (
            "storetrace process=itunesstored stage=storefront_absent event_us=1791000000203000 activity=12 parent=7",
            "storetrace process=itunesstored stage=storefront_absent event_us=1791000000100000 activity=11 parent=7",
            "amsfailure stage=sap_context_missing process=itunesstored event_us=1791000000201000 activity=12 parent=7",
            "catalogtransport process=itunesstored stage=summary status=500 source=network task=1 event_us=1791000000200000 activity=12 parent=7",
            "storetrace process=AppStore stage=storefront_absent",
            "storetrace process=itunesstored stage=prewarm event_us=1791000000000000 activity=11 parent=7",
            "storetrace process=UNKNOWN stage=storefront_absent event_us=1791000000000000 activity=12 parent=7",
        ))
        result = sanitized_oslog(source)
        first, task, last = result["catalog_error_timeline"]
        self.assertEqual(first, {"process": "itunesstored", "first_failure": "storefront_absent", "at_ms": 0.0})
        self.assertEqual(task["summary_ms"], 100.0)
        self.assertEqual(task["first_failure_activity"]["failure_stages"],
                         {"storefront_absent": "different_activities", "sap_context_missing": "shared_activity"})
        self.assertEqual(last["at_ms"], 101.0)
        self.assertEqual(result["store_stage_counts"]["itunesstored"], {"storefront_absent": 2, "prewarm": 1})
        self.assertEqual(result["store_stage_counts"]["AppStore"], {"storefront_absent": 1})
        self.assertNotIn("179100", json.dumps(result))

    @patch("x910_ams_observe.time.sleep")
    @patch("x910_ams_observe.stack.query")
    def test_native_profile_regions_are_independent_of_missing_keys(self, query, _sleep):
        query.side_effect = [
            ({}, "amsbag started profile=AppStore version=1 key=store_region"),
            ({}, "amsbag phase=waiting_original_value active=1"),
            ({}, "amsbag phase=finished_value active=0 elapsed=1.2 value=1 error=0 domain=none code=0\n"
                 "amsbag store_region=es\nPRIVATE"),
            ({}, "amsbag started profile=Music version=1 key=store_region"),
            ({}, "amsbag phase=finished_error active=0 elapsed=1.0 value=0 error=1 domain=AMSErrorDomain code=204"),
        ]
        self.assertEqual(media_profile_regions("localhost"), {"AppStore": "es", "Music": "key_missing"})

    @patch("x910_ams_observe.stack.query", return_value=({}, "unknown command"))
    def test_legacy_helper_does_not_report_a_missing_region(self, query):
        self.assertEqual(media_profile_regions("localhost"), {
            "AppStore": "probe_unavailable", "Music": "probe_unavailable",
        })
        self.assertEqual(query.call_count, 2)

    def test_activity_evidence_requires_a_numbered_same_process_group(self):
        prefix = "X910HELPER 1791000002.0 "
        source = "\n".join(prefix + item for item in (
            "catalogactivitycontrol marker=outside activity=none parent=none",
            "catalogactivitycontrol marker=group_a1 activity=101 parent=none",
            "catalogactivitycontrol marker=group_a2 activity=101 parent=none",
            "catalogactivitycontrol marker=group_b activity=102 parent=none",
            "catalogactivitycontrol marker=child_a activity=103 parent=101",
            "amsfailure stage=mescal_session_failed process=AppStore activity=117 parent=121",
            "amsfailure stage=token_encoding_failed process=AppStore activity=118 parent=119",
            "amsfailure stage=hardware_info process=AppStore activity=none parent=none",
            "amsfailure stage=hardware_info process=Music activity=117 parent=117",
            "catalogtransport process=AppStore stage=resumed task=1 activity=117 parent=119",
            "catalogtransport process=AppStore stage=summary status=401 source=network task=1 activity=none",
            "catalogtransport process=AppStore stage=finished_with_error code=-999 task=1 activity=unavailable",
            "catalogtransport process=AppStore stage=summary status=401 source=cache task=2 activity=118",
        ))
        result = sanitized_oslog(source)

        self.assertEqual(result["catalog_activity_control"], {"markers": 5, "qualified": True, "parent_qualified": True})
        self.assertEqual(result["catalog_401_activity"], {"AppStore": [{
            "network_activity_groups": 1,
            "network_no_activity_observed": True,
            "failure_stages": {
                "mescal_session_failed": "shared_activity",
                "token_encoding_failed": "different_activities",
                "hardware_info": "unavailable",
            },
            "network_parent_groups": 1,
            "failure_parent_relations": {
                "mescal_session_failed": "different_parents",
                "token_encoding_failed": "shared_parent",
                "hardware_info": "unavailable",
            },
        }]})
        self.assertNotIn("117", json.dumps(result))
        invalid = sanitized_oslog(source.replace("group_b activity=102", "group_b activity=101"))
        self.assertFalse(invalid["catalog_activity_control"]["qualified"])
        direct = sanitized_oslog(source.replace("process=AppStore activity=118 parent=119", "process=AppStore activity=118 parent=117"))
        self.assertEqual(direct["catalog_401_activity"]["AppStore"][0]["failure_parent_relations"]["token_encoding_failed"], "direct_parent")

    def test_500_and_401_timeline_uses_one_clock_across_processes(self):
        prefix = "X910HELPER 1791000002.0 "
        source = "\n".join(prefix + item for item in (
            "catalogtransport process=Music stage=summary status=401 source=network task=1 event_us=1791000000500000",
            "amsfailure stage=token_encoding_failed process=itunescloudd event_us=1791000000280000",
            "catalogtransport process=itunescloudd stage=summary status=500 source=network connection_service=itunes task=1 event_us=1791000000240000",
            "catalogtransport process=itunescloudd stage=resumed task=1 event_us=1791000000100000",
            "catalogtransport process=itunescloudd stage=http_response status=500 task=1 event_us=1791000000200000",
            "catalogtransport process=itunescloudd stage=finished_successfully task=1 event_us=1791000000250000",
            "amsfailure stage=token_encoding_failed process=itunescloudd event_us=1791000000270000",
            "catalogtransport process=Music stage=resumed task=1 event_us=1791000000300000",
            "catalogtransport process=Music stage=finished_with_error code=-999 task=1 event_us=1791000000500321",
            "catalogtransport process=Music stage=summary status=500 source=cache task=2 event_us=1791000000000000",
            "catalogtransport process=Music stage=summary status=500 source=network task=3 event_us=1791000000000000",
            "catalogtransport process=Music stage=summary status=200 source=network task=3 event_us=1791000000100000",
            "catalogtransport process=Music stage=summary status=500 source=network task=0 event_us=1791000000000000",
        ))
        result = sanitized_oslog(source)
        self.assertEqual(result["catalog_error_timeline"], [
            {"process": "itunescloudd", "status": 500, "resume_ms": 0.0, "response_ms": 100.0,
             "summary_ms": 140.0, "finish_ms": 150.0},
            {"process": "itunescloudd", "first_failure": "token_encoding_failed", "at_ms": 170.0},
            {"process": "Music", "status": 401, "resume_ms": 200.0, "summary_ms": 400.0, "cancel_ms": 400.321},
        ])
        self.assertNotIn("179100", json.dumps(result))

    def test_timeline_matches_only_first_local_failure_per_process(self):
        prefix = "X910HELPER 1791000002.0 "
        source = "\n".join(prefix + item for item in (
            "catalogtransport process=Music stage=summary status=500 source=network task=1 event_us=1791000000200000 activity=104 parent=101",
            "amsfailure stage=mescal_session_failed process=Music event_us=1791000000500000 activity=104 parent=101",
            "amsfailure stage=mescal_session_failed process=Music event_us=1791000000206000 activity=113 parent=104",
            "amsfailure stage=mescal_session_failed process=itunescloudd event_us=1791000000201000 activity=104 parent=101",
            "catalogtransport process=Music stage=summary status=500 source=network task=2 event_us=1791000000400000 activity=113 parent=104",
        ))
        result = sanitized_oslog(source)
        first, _, _, second = result["catalog_error_timeline"]
        self.assertEqual(first["first_failure_activity"]["failure_stages"]["mescal_session_failed"], "different_activities")
        self.assertEqual(first["first_failure_activity"]["failure_parent_relations"]["mescal_session_failed"], "direct_parent")
        self.assertEqual(second["first_failure_activity"]["failure_stages"]["mescal_session_failed"], "shared_activity")
        self.assertNotIn("104", json.dumps(result))

    def test_status_matches_require_process_status_and_numbered_activity(self):
        prefix = "X910HELPER 1791000002.0 "
        status = ("catalogstatus process=Music service=itunes status=500 route=other origin=other "
                  "endpoint=2 published_origin=0 published_path=0 activity=103 parent=101")
        source = "\n".join(prefix + item for item in (
            "catalogtransport process=Music stage=summary status=500 source=network task=1 event_us=1791000000200000 activity=103 parent=101",
            "catalogtransport process=Music stage=finished_successfully task=1 event_us=1791000000300000 activity=none parent=none",
            status, status, status.replace("endpoint=2", "endpoint=1"),
            status.replace("endpoint=2", "endpoint=3").replace("Music", "AppStore"),
            status.replace("endpoint=2", "endpoint=4").replace("500", "401"),
            status.replace("endpoint=2", "endpoint=5").replace("103", "none"),
            status.replace("endpoint=2", "endpoint=6").replace("103", "104"),
            status.replace("endpoint=2", "endpoint=7").replace("itunes", "other"),
            status.replace("endpoint=2", "endpoint=0"),
        ))
        result = sanitized_oslog(source)
        self.assertEqual(result["catalog_error_timeline"][0]["same_activity_itunes_endpoints"], [1, 2])
        self.assertNotIn("103", json.dumps(result))

    def test_401_timing_uses_event_clocks_and_keeps_raw_times_private(self):
        prefix = "X910HELPER 1791000002.0 "
        source = "\n".join(prefix + item for item in (
            "amsfailure stage=token_encoding_failed process=AppStore event_us=1791000000100000",
            "catalogtransport process=AppStore stage=http_response status=401 task=1 event_us=1791000000200000",
            "catalogtransport process=AppStore stage=summary status=401 source=network connection_service=itunes task=1 event_us=1791000000201000",
            "catalogtransport process=AppStore stage=finished_with_error code=-999 task=1 event_us=1791000000203000",
            "catalogtransport process=AppStore stage=resumed task=1 event_us=1791000000150000",
            "amsfailure stage=mescal_session_failed process=AppStore event_us=1791000000050000",
            "amsfailure stage=hardware_info process=Music event_us=1791000000010000",
            "catalogtransport process=AppStore stage=http_response status=401 task=2 event_us=1791000001500000",
            "catalogtransport process=AppStore stage=summary status=401 source=cache task=2 event_us=1791000001510000",
            "catalogtransport process=Music stage=resumed task=1 event_us=1791000000160000",
            "catalogtransport process=Music stage=summary status=401 source=network task=1 event_us=1791000000270000",
            "catalogtransport process=Music stage=finished_with_error code=-999 task=1 event_us=1791000000275000",
        ))
        result = sanitized_oslog(source)

        self.assertEqual(result["catalog_401_timing"], {
            "AppStore": [{
                "anchor": "response",
                "first_local_failure_ms": {"token_encoding_failed": -100.0, "mescal_session_failed": -150.0},
                "resume_ms": -50.0,
                "cancel_ms": 3.0,
            }],
            "Music": [{
                "anchor": "resume",
                "first_local_failure_ms": {"hardware_info": -150.0},
                "cancel_ms": 115.0,
            }],
        })
        self.assertNotIn("1791000000", json.dumps(result))

    def test_sanitization_and_counts(self):
        sample = (
            "X910HELPER 1791000000.0 log event=1791000000.123456 "
            "process=amsaccountsd[71] type=0x400 source=proc_name "
            "subsystem=com.apple.ams category=general: "
            "AMSBagNetworkTask Encoding request for URL: "
            "https://example.invalid/?token=PRIVATE_SECRET\n"
            "X910HELPER 1791000001.0 log event=1791000001.123456 "
            "process=appstored[123] type=0x480 source=proc_name "
            "subsystem=com.apple.store category=general: "
            "NSURLError -1009 for account PERSONAL_EMAIL\n"
            "X910HELPER 1791000002.0 log event=1791000002.123456 "
            "process=unrelated[70] type=0x400 source=proc_name "
            "subsystem=other category=general: PRIVATE_UNRELATED\n"
            "X910HELPER 1791000003.0 oslog 18 s "
            "amsaccountsd,appstored flags 180: events 1000 lines 2\n"
        )
        result = sanitized_oslog(sample)
        output = json.dumps(result)
        self.assertEqual(result["filtered_event_lines"], 2)
        self.assertEqual(result["process_event_counts"], {
            "amsaccountsd": 1, "appstored": 1})
        self.assertEqual(result["category_counts"]["bag_task_start"], 1)
        self.assertEqual(result["category_counts"]["network_error"], 1)
        self.assertEqual(result["code_mentions_unverified"]["-1009"], 1)
        self.assertEqual(result["stream_counters"]["seen_by_stream"], 1000)
        for secret in ("PRIVATE_SECRET", "PERSONAL_EMAIL", "example.invalid", "PRIVATE_UNRELATED"):
            self.assertNotIn(secret, output)

    def test_full_stream_counters_no_sensitive_output(self):
        source = (
            "X910HELPER 1791000001.0 oslog entry type 480 pid 721 path@28 0xSECRET\n"
            "X910HELPER 1791000002.0 oslog 18 s Music,amsaccountsd flags 180: "
            "events 28833 lines 0 imagepath 0 proc_name 123 "
            "unresolved_pid 200 unknown_sampled 14 unknown_suppressed 186 "
            "name_mismatch 50 filtered 28300 bad_entry 20 bad_offset 12 "
            "bad_header 33 bad_timestamp 21 decode_error 7\n"
        )
        result = sanitized_oslog(source)
        counters = result["stream_counters"]
        self.assertEqual(counters["seen_by_stream"], 28833)
        self.assertEqual(counters["decoded_lines"], 0)
        self.assertEqual(counters["filtered"], 28300)
        self.assertEqual(counters["bad_timestamp"], 21)
        self.assertEqual(counters["unresolved_pid"], 200)
        self.assertEqual(counters["decode_error"], 7)
        self.assertEqual(result["entry_header_samples"],
                         [{"type_hex": "480", "path_offset": 28}])
        self.assertNotIn("SECRET", json.dumps(result))
        self.assertTrue(result["query_ok"])

    def test_empty_and_failure_without_raw_text(self):
        self.assertFalse(sanitized_oslog("")["query_ok"])
        out = sanitized_oslog("X910HELPER 1791000000.0 oslog: no stream (flags 180)")
        self.assertIsNone(out["stream_counters"])
        self.assertFalse(out["query_ok"])
        self.assertEqual(out["stream_error"], "no_stream")
        self.assertEqual(out["filtered_event_lines"], 0)
        self.assertNotIn("X910HELPER", json.dumps(out))
        self.assertFalse(sanitized_oslog("X910HELPER 1791000000.0 amsdiag no capture")["query_ok"])

    def test_native_metadata_snapshot_preserves_failure_stages(self):
        source = (
            "X910HELPER 1791000001.0 amsfailure stage=hardware_info status=-42053\n"
            "X910HELPER 1791000001.0 amsfailure stage=mescal_session_failed\n"
            "X910HELPER 1791000001.1 amsfailure stage=token_encoding_failed\n"
            "X910HELPER 1791000001.1 amserror domain=AMSErrorDomain code=314\n"
            "X910HELPER 1791000001.1 amsfailure stage=PRIVATE_TEST_SECRET\n"
            "X910HELPER 1791000002.0 oslogbg 18 s Music flags 180: events 1000 lines 4\n"
        )

        result = sanitized_oslog(source)

        self.assertEqual(result["native_stage_counts"], {
            "hardware_info": 1, "mescal_session_failed": 1, "token_encoding_failed": 1,
        })
        self.assertEqual(result["native_stage_statuses"], {"hardware_info": {"-42053": 1}})
        self.assertEqual(result["native_error_codes"], {"AMSErrorDomain": {"314": 1}})
        self.assertEqual(result["stream_counters"]["decoded_lines"], 4)
        self.assertNotIn("PRIVATE_TEST_SECRET", json.dumps(result))

    def test_storefront_trace_keeps_only_known_stages_and_processes(self):
        source = (
            "X910HELPER 1791000001.0 storetrace process=AppStore stage=guid_bag_absent\n"
            "X910HELPER 1791000001.0 storetrace process=jetpackassetd stage=prewarm\n"
            "X910HELPER 1791000001.0 storetrace process=PRIVATE_PROCESS stage=app_sso\n"
            "X910HELPER 1791000001.0 storetrace process=AppStore stage=private_message\n"
        )

        result = sanitized_oslog(source)

        self.assertTrue(result["query_ok"])
        self.assertEqual(result["store_stage_counts"], {
            "AppStore": {"guid_bag_absent": 1}, "jetpackassetd": {"prewarm": 1},
        })
        self.assertNotIn("PRIVATE_PROCESS", json.dumps(result))
        self.assertNotIn("private_message", json.dumps(result))

    def test_catalog_trace_keeps_only_fixed_processes_stages_and_status(self):
        source = (
            "X910HELPER 1791000001.0 amsfailure stage=token_encoding_failed process=Music\n"
            "X910HELPER 1791000001.0 catalogtransport process=musicd stage=http_response status=200 task=1\n"
            "X910HELPER 1791000001.0 catalogtransport process=musicd stage=summary status=200 source=cache task=1\n"
            "X910HELPER 1791000001.0 catalogtransport process=musicd stage=finished_successfully task=1\n"
            "X910HELPER 1791000001.0 catalogtransport process=Music stage=finished_with_error code=-999 task=3\n"
            "X910HELPER 1791000001.0 catalogtransport process=Music stage=summary status=401 source=network connection_service=music task=3\n"
            "X910HELPER 1791000001.0 catalogtransport process=Music stage=sso_manage status=401 service=music task=3\n"
            "X910HELPER 1791000001.0 catalogtransport process=Music stage=request_url service=music route=catalog task=3\n"
            "X910HELPER 1791000001.0 catalogtransport process=Music stage=http_response status=200 PRIVATE_URL\n"
            "X910HELPER 1791000001.0 catalogtransport process=PRIVATE_PROCESS stage=upload_started\n"
            "X910HELPER 1791000001.0 catalogstatus process=AppStore service=appstore status=500\n"
            "X910HELPER 1791000001.0 catalogstatus process=AppStore service=PRIVATE_HOST status=500\n"
            "X910HELPER 1791000001.0 catalogstatus process=Music service=itunes status=500 route=bag origin=bag endpoint=8 published_origin=1 published_path=0\n"
            "X910HELPER 1791000001.0 catalogstatus process=Music service=itunes status=500 route=PRIVATE_PATH\n"
            "X910HELPER 1791000001.0 catalogstatus process=Music service=itunes status=500 route=bag origin=PRIVATE_HOST endpoint=8\n"
        )

        result = sanitized_oslog(source)

        self.assertEqual(result["native_stage_counts_by_process"], {
            "Music": {"token_encoding_failed": 1},
        })
        self.assertEqual(result["catalog_transport_counts"], {
            "musicd": {"http_response status=200": 1, "summary status=200 source=cache": 1,
                       "finished_successfully": 1},
            "Music": {"finished_with_error code=-999": 1, "summary status=401 source=network connection_service=music": 1,
                      "sso_manage status=401 service=music": 1, "request_url service=music route=catalog": 1},
        })
        self.assertEqual(result["catalog_transport_tasks"]["musicd"], {
            "observed": 1, "resumed": 0, "reported_http_success": 1, "cache_hit": 1,
            "completed_without_error": 1, "completed_with_error": 0,
            "status_by_completion": {"status=200 source=cache completion=ok": 1},
        })
        self.assertEqual(result["catalog_transport_tasks"]["Music"]["status_by_error"],
                         {"status=401 source=network code=-999": 1})
        self.assertEqual(result["catalog_transport_tasks"]["Music"]["status_by_request"],
                         {"status=401 source=network service=music route=catalog": 1})
        self.assertEqual(result["catalog_transport_tasks"]["Music"]["status_by_connection"],
                         {"status=401 source=network service=music": 1})
        self.assertEqual(result["catalog_status_counts"], {
            "AppStore": {"appstore": {"500": 1}}, "Music": {"itunes": {"500": 1}},
        })
        self.assertEqual(result["catalog_route_counts"], {"Music": {"itunes": {"bag": {"500": 1}}}})
        self.assertEqual(result["catalog_endpoint_counts"], {"Music": {"itunes": {"bag:8": {"500": 1}}}})
        self.assertEqual(result["catalog_public_bag_matches"], {"Music": {"8": {"origin": True, "path": False}}})
        self.assertNotIn("PRIVATE_", json.dumps(result))


if __name__ == "__main__":
    unittest.main()
