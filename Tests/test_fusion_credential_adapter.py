"""Regression for NinebotDash 1.6.6/1.6.7 manual-key migration changes."""
import pathlib
import tempfile
import unittest

from Tools import prepare_fusion as fusion


LEGACY_LOAD = "            bleCredentials = try credentialStore.loadCredentials()"
# Exact upstream v1.6.7 loadStoredBLEConfig fragment (GPL-3.0-only with NOTICE).
MIGRATED_LOAD = '''            var loadedManual = try credentialStore.loadCredentials()
            if !hasEverConnectedBLE,
               var manual = loadedManual,
               manual.protocolKind == .v2Auth,
               NinebotBLECredentials.preferredManualOfflineProtocol(sn: manual.sn, bleKeyHex: manual.bleKeyHex) == .shortFrameAuth {
                manual.protocolKind = .shortFrameAuth
                loadedManual = manual
                try? credentialStore.saveCredentials(manual)
            }
            bleCredentials = loadedManual'''
PROFILE = '''            pairedBLECredentials = try credentialStore.loadPairedCredentials()
            if let savedProfile = try credentialStore.loadProfile() {
                vehicleProfile = savedProfile
                bleClient.updateProfile(savedProfile)
            }'''


class SharedCredentialAdapterTests(unittest.TestCase):
    def setUp(self):
        fusion.PATCH_ERRORS.clear()
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.addCleanup(fusion.PATCH_ERRORS.clear)
        self.path = pathlib.Path(self.directory.name) / "DashboardController.swift"

    def patch(self, load):
        original = "    private func loadStoredBLEConfig() {\n        do {\n" + load + "\n" + PROFILE + "\n        }\n    }\n"
        self.path.write_text(original, encoding="utf-8")
        fusion.patch_shared_vehicle_credentials(self.path)
        return original, self.path.read_text(encoding="utf-8")

    def test_legacy_layout_keeps_profile_but_not_independent_keys(self):
        _, result = self.patch(LEGACY_LOAD)
        self.assertEqual(fusion.PATCH_ERRORS, [])
        self.assertIn(PROFILE, result)
        self.assertNotIn("credentialStore.loadCredentials()", result)
        self.assertIn("shared confirmed-key bridge", result)

    def test_new_migration_is_removed_as_a_complete_block(self):
        _, result = self.patch(MIGRATED_LOAD)
        self.assertEqual(fusion.PATCH_ERRORS, [])
        self.assertIn(PROFILE, result)
        for removed in ("loadedManual", "saveCredentials(manual)", "preferredManualOfflineProtocol"):
            self.assertNotIn(removed, result)
        self.assertIn("shared confirmed-key bridge", result)

    def test_unknown_migration_is_rejected_without_partial_rewrite(self):
        original, result = self.patch(MIGRATED_LOAD.replace("if !hasEverConnectedBLE,", "if shouldMigrateManualKey,"))
        self.assertTrue(fusion.PATCH_ERRORS)
        self.assertEqual(result, original)

    def test_duplicate_loads_are_rejected_without_partial_rewrite(self):
        original, result = self.patch(MIGRATED_LOAD + "\n" + MIGRATED_LOAD)
        self.assertTrue(fusion.PATCH_ERRORS)
        self.assertEqual(result, original)

    def test_mixed_layouts_cannot_silently_keep_a_second_key_source(self):
        _, result = self.patch(MIGRATED_LOAD + "\n" + LEGACY_LOAD)
        self.assertTrue(fusion.PATCH_ERRORS)
        self.assertIn("credentialStore.loadCredentials()", result)


if __name__ == "__main__":
    unittest.main()
