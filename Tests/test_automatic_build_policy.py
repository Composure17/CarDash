import copy
import unittest

from Tools.cardash_sync import builds_allowed, candidate_key, decide, record_result
from test_cardash_sync import candidate


class AutomaticBuildPolicyTests(unittest.TestCase):
    def test_missing_or_non_boolean_policy_stays_paused(self):
        for value in ({}, {"automatic_build_enabled": False}, {"automatic_build_enabled": "true"}):
            self.assertFalse(builds_allowed(value))

    def test_manual_request_can_validate_a_paused_integration(self):
        self.assertTrue(builds_allowed({}, True))

    def test_success_does_not_enable_automatic_builds_without_opt_in(self):
        state = record_result({}, candidate(), "success", "run", 1)
        self.assertFalse(builds_allowed(state))

    def test_reviewed_success_enables_future_automatic_builds(self):
        state = record_result({}, candidate(), "success", "run", 1, enable_auto_after_success=True)
        self.assertTrue(builds_allowed(state))
        self.assertEqual(decide(candidate(), state), "already-successful")

    def test_failure_pauses_all_future_versions_and_preserves_latest_ipa(self):
        c = candidate()
        state = record_result({}, c, "success", "success-run", 1, enable_auto_after_success=True)
        changed = copy.deepcopy(c)
        changed["upstreams"]["NinebotDash"]["sha"] = "6" * 40
        failed = record_result(state, changed, "failure", "failed-run", enable_auto_after_success=True)
        self.assertFalse(builds_allowed(failed))
        self.assertEqual(failed["latest_success"]["candidate_key"], candidate_key(c))
        self.assertTrue(builds_allowed(state))
        newer = copy.deepcopy(changed)
        newer["upstreams"]["NinebotDash"]["sha"] = "7" * 40
        self.assertEqual(decide(newer, failed), "build")
        self.assertFalse(builds_allowed(failed))

    def test_automatic_success_keeps_previously_enabled_policy(self):
        state = record_result({"automatic_build_enabled": True}, candidate(), "success", "run", 1)
        self.assertTrue(builds_allowed(state))


if __name__ == "__main__":
    unittest.main()
