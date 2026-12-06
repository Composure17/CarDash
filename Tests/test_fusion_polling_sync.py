import pathlib
import tempfile
import unittest

from Tools import prepare_fusion as fusion


COUNTERS = '''        let speedPolls = vehicle.auditedRequests.filter { !$0.isHandshake && $0.board == 0x01 && $0.register == 0x26 }.count
        let gearPolls = vehicle.auditedRequests.filter { !$0.isHandshake && $0.board == 0x01 && $0.register == 0x09 }.count'''
ASSERTIONS = '''        XCTAssertLessThan(twoShiftsSec, 1.0)
        XCTAssertGreaterThanOrEqual(gearPolls, 3)
        XCTAssertGreaterThan(speedPolls, gearPolls)'''


class GearPollingSynchronizationTests(unittest.TestCase):
    def setUp(self):
        fusion.PATCH_ERRORS.clear()
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.addCleanup(fusion.PATCH_ERRORS.clear)
        self.path = pathlib.Path(self.directory.name) / "Tests.swift"

    def patch(self, text):
        self.path.write_text(text, encoding="utf-8")
        fusion.synchronize_gear_polling_test(self.path)
        return self.path.read_text(encoding="utf-8")

    def test_original_bounds_remain_and_snapshot_wait_is_bounded(self):
        source = "func testVehicleGearBLEClientPollingTransitionLogsAndNitroCoexistence() {\n" + COUNTERS + "\n" + ASSERTIONS + "\n}"
        result = self.patch(source)
        self.assertEqual(fusion.PATCH_ERRORS, [])
        self.assertIn(ASSERTIONS, result)
        self.assertIn("addingTimeInterval(1.0)", result)
        self.assertIn("gears >= 3 && speeds > gears", result)
        self.assertIn("let speedPolls = pollingSnapshot.filter", result)
        self.assertIn("let gearPolls = pollingSnapshot.filter", result)

    def test_legacy_source_without_the_new_test_is_untouched(self):
        source = "func legacyTest() {}"
        self.assertEqual(self.patch(source), source)
        self.assertEqual(fusion.PATCH_ERRORS, [])

    def test_unknown_sampling_layout_fails_without_partial_patch(self):
        source = "func testVehicleGearBLEClientPollingTransitionLogsAndNitroCoexistence() { changedCounters() }"
        self.assertEqual(self.patch(source), source)
        self.assertTrue(fusion.PATCH_ERRORS)
