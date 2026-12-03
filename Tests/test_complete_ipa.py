import hashlib
from pathlib import Path
import plistlib
import shutil
import struct
import subprocess
import tempfile
import unittest
import zipfile

from Tools.complete_ipa import complete_ipa, inspect_ipa


RESOURCES = ("certificate.p7b", "leaf.cer", "private.x963")


def write_ipa(path, resources=None, *, unsafe=False, simulator=False, mach_platform=2,
              mach_filetype=2, code_signature=False, signing_files=False, no_commands=False):
    info = {"CFBundleIdentifier": "local.lok.ridescreen.fusion", "CFBundleExecutable": "CarDash",
            "CFBundleShortVersionString": "1.3.0", "CFBundleVersion": "1001",
            "CFBundleSupportedPlatforms": ["iPhoneSimulator" if simulator else "iPhoneOS"]}
    commands = b"" if no_commands else struct.pack("<6I", 0x32, 24, mach_platform, 0x100000, 0x110000, 0)
    count = 0 if no_commands else 1
    if code_signature:
        commands += struct.pack("<4I", 0x1d, 16, 0, 0)
        count += 1
    binary = struct.pack("<IIIIIIII", 0xfeedfacf, 0x0100000c, 0, mach_filetype, count, len(commands), 0, 0) + commands + b"UNCHANGED-CODE"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("Payload/CarDash.app/Info.plist", plistlib.dumps(info))
        archive.writestr("Payload/CarDash.app/CarDash", binary)
        for name, value in (resources or {}).items():
            archive.writestr("Payload/CarDash.app/" + name, value)
        if signing_files:
            archive.writestr("Payload/CarDash.app/_CodeSignature/CodeResources", b"old signature")
        if unsafe:
            archive.writestr("../outside", b"escape")
    return binary


class CompleteIPATests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shared = tempfile.TemporaryDirectory()
        root = Path(cls.shared.name)
        cls.openssl = shutil.which("openssl")
        if not cls.openssl:
            raise unittest.SkipTest("OpenSSL is required for certificate validation")
        scalar = b"\0" * 31 + b"\1"
        sec1 = bytes.fromhex("30310201010420") + scalar + bytes.fromhex("a00a06082a8648ce3d030107")
        (root / "key.der").write_bytes(sec1)
        def run(*args):
            return subprocess.run([cls.openssl, *args], check=True, capture_output=True).stdout
        public = run("pkey", "-inform", "DER", "-in", str(root / "key.der"), "-pubout", "-outform", "DER")[-65:]
        run("req", "-new", "-x509", "-keyform", "DER", "-key", str(root / "key.der"),
            "-out", str(root / "leaf.pem"), "-days", "1", "-subj", "/CN=CarDashFixture")
        leaf = run("x509", "-in", str(root / "leaf.pem"), "-outform", "DER")
        chain = run("crl2pkcs7", "-nocrl", "-certfile", str(root / "leaf.pem"), "-outform", "DER")
        cls.resources = {"private.x963": public + scalar, "leaf.cer": leaf, "certificate.p7b": chain}

    @classmethod
    def tearDownClass(cls):
        cls.shared.cleanup()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.build = self.root / "build.ipa"
        self.donor = self.root / "donor.ipa"
        self.output = self.root / "complete.ipa"
        self.binary = write_ipa(self.build)
        write_ipa(self.donor, self.resources)

    def tearDown(self):
        self.temp.cleanup()

    def donor_hash(self):
        return hashlib.sha256(self.donor.read_bytes()).hexdigest()

    def test_completion_preserves_executable_and_restores_all_resources(self):
        report = complete_ipa(self.donor, self.build, self.output, self.donor_hash())
        self.assertTrue(report["executable_unchanged"])
        self.assertFalse(report["signed"])
        self.assertFalse(report["device_tested"])
        with zipfile.ZipFile(self.output) as archive:
            self.assertEqual(archive.read("Payload/CarDash.app/CarDash"), self.binary)
            for name in RESOURCES:
                self.assertEqual(archive.read("Payload/CarDash.app/" + name), self.resources[name])
            self.assertNotIn("Payload/CarDash.app/_CodeSignature/CodeResources", archive.namelist())

    def test_bad_donor_digest_never_creates_output(self):
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            complete_ipa(self.donor, self.build, self.output, "0" * 64)
        self.assertFalse(self.output.exists())

    def test_missing_identity_never_creates_output(self):
        write_ipa(self.donor, {"leaf.cer": self.resources["leaf.cer"]})
        with self.assertRaisesRegex(ValueError, "identity"):
            complete_ipa(self.donor, self.build, self.output, self.donor_hash())
        self.assertFalse(self.output.exists())

    def test_zip_traversal_is_rejected(self):
        write_ipa(self.build, unsafe=True)
        with self.assertRaisesRegex(ValueError, "path"):
            inspect_ipa(self.build)

    def test_simulator_ipa_is_rejected(self):
        write_ipa(self.build, simulator=True)
        with self.assertRaisesRegex(ValueError, "iPhoneOS"):
            inspect_ipa(self.build)

    def test_arm64_simulator_binary_cannot_claim_device_platform_in_plist(self):
        write_ipa(self.build, mach_platform=7)
        with self.assertRaisesRegex(ValueError, "platform"):
            inspect_ipa(self.build)

    def test_dylib_cannot_be_packaged_as_the_app_executable(self):
        write_ipa(self.build, mach_filetype=6)
        with self.assertRaisesRegex(ValueError, "executable"):
            inspect_ipa(self.build)

    def test_header_without_platform_load_commands_is_rejected(self):
        write_ipa(self.build, no_commands=True)
        with self.assertRaises(ValueError):
            inspect_ipa(self.build)

    def test_code_signature_load_command_is_rejected(self):
        write_ipa(self.build, code_signature=True)
        with self.assertRaisesRegex(ValueError, "sign"):
            inspect_ipa(self.build)

    def test_signing_files_are_rejected(self):
        write_ipa(self.build, signing_files=True)
        with self.assertRaisesRegex(ValueError, "sign"):
            inspect_ipa(self.build)

    def test_existing_output_is_not_overwritten(self):
        self.output.write_bytes(b"previous release")
        with self.assertRaises(FileExistsError):
            complete_ipa(self.donor, self.build, self.output, self.donor_hash())
        self.assertEqual(self.output.read_bytes(), b"previous release")


if __name__ == "__main__":
    unittest.main()
