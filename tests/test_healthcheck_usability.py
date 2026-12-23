import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from healthcheck_usability import assess_usability  # noqa: E402

FULL = {
    "healthz_status": 200,
    "auth_configured": True,
    "account_configured": True,
    "model_configured": True,
    "configured_items": ["auth", "account", "backend"],
    "probe_result": "ok",
}


class TestAssessUsability(unittest.TestCase):
    def test_fully_configured_probe_ok_is_usable(self):
        r = assess_usability(dict(FULL))
        self.assertEqual(r["verdict"], "usable")
        self.assertTrue(r["usable"])

    def test_healthz_200_but_no_account_is_empty_workbench(self):
        r = assess_usability({**FULL, "account_configured": False})
        self.assertEqual(r["verdict"], "empty_workbench")
        self.assertFalse(r["usable"])

    def test_healthz_200_nothing_configured_is_unconfigured(self):
        r = assess_usability(
            {
                "healthz_status": 200,
                "auth_configured": False,
                "account_configured": False,
                "model_configured": False,
                "configured_items": [],
                "probe_result": "not_run",
            }
        )
        self.assertEqual(r["verdict"], "unconfigured")

    def test_healthz_200_no_config_evidence_is_unconfigured(self):
        self.assertEqual(assess_usability({"healthz_status": 200})["verdict"], "unconfigured")

    def test_configured_but_probe_not_run_is_unverified(self):
        r = assess_usability({**FULL, "probe_result": "not_run"})
        self.assertEqual(r["verdict"], "probe_unverified")

    def test_configured_but_probe_failed_is_empty_workbench(self):
        r = assess_usability({**FULL, "probe_result": "fail"})
        self.assertEqual(r["verdict"], "empty_workbench")

    def test_healthz_non_2xx_is_down_even_if_configured(self):
        self.assertEqual(assess_usability({**FULL, "healthz_status": 503})["verdict"], "down")

    def test_healthz_missing_never_usable(self):
        ev = {k: v for k, v in FULL.items() if k != "healthz_status"}
        r = assess_usability(ev)
        self.assertEqual(r["verdict"], "probe_unverified")
        self.assertIn("healthz_status", r["gaps"])

    def test_bool_healthz_rejected(self):
        r = assess_usability({**FULL, "healthz_status": True})
        self.assertNotEqual(r["verdict"], "usable")
        self.assertIn("healthz_status", r["gaps"])

    def test_out_of_range_healthz_rejected(self):
        self.assertNotEqual(assess_usability({**FULL, "healthz_status": 999})["verdict"], "usable")

    def test_non_dict_raises(self):
        with self.assertRaises(TypeError):
            assess_usability([("healthz_status", 200)])

    def test_non_string_probe_does_not_crash(self):
        r = assess_usability({**FULL, "probe_result": 200})
        self.assertEqual(r["verdict"], "probe_unverified")

    def test_probe_case_and_space_normalized(self):
        self.assertEqual(assess_usability({**FULL, "probe_result": " OK "})["verdict"], "usable")

    def test_empty_configured_items_is_empty_workbench(self):
        r = assess_usability({**FULL, "configured_items": []})
        self.assertEqual(r["verdict"], "empty_workbench")

    def test_malformed_configured_items_not_crash(self):
        r = assess_usability({**FULL, "configured_items": "auth"})
        self.assertTrue(r["warnings"])
        self.assertEqual(r["verdict"], "usable")  # flags already prove config

    def test_configured_items_with_non_string_malformed(self):
        r = assess_usability({**FULL, "configured_items": ["auth", 3]})
        self.assertTrue(any("configured_items" in w for w in r["warnings"]))

    def test_int_flag_is_unknown_not_true(self):
        r = assess_usability({**FULL, "auth_configured": 1})
        self.assertEqual(r["verdict"], "probe_unverified")

    def test_missing_one_flag_blocks_usable(self):
        ev = {k: v for k, v in FULL.items() if k != "model_configured"}
        self.assertEqual(assess_usability(ev)["verdict"], "probe_unverified")

    def test_items_absent_but_flags_full_still_usable(self):
        ev = {k: v for k, v in FULL.items() if k != "configured_items"}
        self.assertEqual(assess_usability(ev)["verdict"], "usable")

    def test_switch_mismatch_warns_but_keeps_verdict(self):
        r = assess_usability(
            {**FULL, "registration_open": True, "expected_switches": {"registration_open": False}}
        )
        self.assertEqual(r["verdict"], "usable")
        self.assertTrue(any("registration_open" in w for w in r["warnings"]))

    def test_switch_unknown_state_warns_and_gaps(self):
        r = assess_usability({**FULL, "expected_switches": {"auto_update_enabled": False}})
        self.assertIn("switch:auto_update_enabled", r["gaps"])

    def test_malformed_expected_switches_warns(self):
        r = assess_usability({**FULL, "expected_switches": ["registration_open"]})
        self.assertTrue(any("expected_switches" in w for w in r["warnings"]))

    def test_unknown_key_warns(self):
        r = assess_usability({**FULL, "surprise": 1})
        self.assertTrue(any("surprise" in w for w in r["warnings"]))

    def test_input_not_mutated(self):
        ev = copy.deepcopy(FULL)
        assess_usability(ev)
        self.assertEqual(ev, FULL)

    def test_probe_detail_never_echoed(self):
        r = assess_usability({**FULL, "probe_detail": "example-secret-note"})
        self.assertNotIn("example-secret-note", str(r))

    def test_empty_workbench_not_masked_by_unrun_probe(self):
        r = assess_usability({**FULL, "model_configured": False, "probe_result": "not_run"})
        self.assertEqual(r["verdict"], "empty_workbench")


if __name__ == "__main__":
    unittest.main()
