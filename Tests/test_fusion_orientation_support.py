import pathlib
import tempfile
import unittest

from Tools.prepare_fusion import extract_orientation_support


ENTRY = '''// Upstream copyright retained.
#if os(iOS)
import UIKit
final class AppOrientationDelegate: NSObject, UIApplicationDelegate {
    static var orientationMask: UIInterfaceOrientationMask = .allButUpsideDown
}
@MainActor
enum OrientationController {
    static func lockLandscape() { AppOrientationDelegate.orientationMask = .landscape }
    static func unlockToDefault() { AppOrientationDelegate.orientationMask = .allButUpsideDown }
}
struct OpenNinebotDashIntent: AppIntent { }
@main
struct NinebotDashApp: App { }
#endif
'''


class OrientationSupportTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = pathlib.Path(directory.name)
        self.entry = root / "NinebotDashApp.swift"
        self.output = root / "DashOrientationSupport.swift"

    def test_helper_retains_mask_and_rotation_without_entry_or_intent(self):
        self.entry.write_text(ENTRY, encoding="utf-8")
        self.assertTrue(extract_orientation_support(self.entry, self.output))
        result = self.output.read_text(encoding="utf-8")
        self.assertIn("Upstream copyright retained", result)
        self.assertIn("static func lockLandscape()", result)
        self.assertIn("static func unlockToDefault()", result)
        self.assertIn("AppOrientationDelegate.orientationMask", result)
        self.assertNotIn("@main", result)
        self.assertNotIn("OpenNinebotDashIntent", result)
        self.assertTrue(result.endswith("#endif\n"))

    def test_legacy_entry_does_not_add_a_helper(self):
        self.entry.write_text("@main struct NinebotDashApp: App {}", encoding="utf-8")
        self.assertFalse(extract_orientation_support(self.entry, self.output))
        self.assertFalse(self.output.exists())

    def test_unknown_helper_boundary_is_rejected(self):
        self.entry.write_text(ENTRY.replace("OpenNinebotDashIntent", "ChangedIntent"), encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "boundary"):
            extract_orientation_support(self.entry, self.output)
        self.assertFalse(self.output.exists())

    def test_another_entry_point_cannot_be_copied(self):
        self.entry.write_text(ENTRY.replace("enum OrientationController", "@main enum OrientationController"), encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "layout"):
            extract_orientation_support(self.entry, self.output)
        self.assertFalse(self.output.exists())
