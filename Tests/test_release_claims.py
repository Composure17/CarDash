import unittest

from Tools.cardash_sync import verify_release_claims


class ReleaseClaimsTests(unittest.TestCase):
    def fixture(self):
        report = {"device_tested": False, "apple_authentication_tested": False, "sha256": "a" * 64}
        manifest = {"files": {
            "CarDash-unsigned.ipa": {"sha256": "a" * 64},
            "CarDash-source.tar.gz": {"sha256": "b" * 64},
            "candidate.json": {"sha256": "c" * 64},
            "verification.json": {"sha256": "d" * 64},
            "SHA256SUMS": {"sha256": "e" * 64}}}
        sums = ("a" * 64 + "  CarDash-unsigned.ipa\n" +
                "b" * 64 + "  CarDash-source.tar.gz\n" +
                "c" * 64 + "  candidate.json\n" +
                "d" * 64 + "  verification.json\n")
        return report, manifest, sums

    def test_current_checksums_and_unverified_claims_are_accepted(self):
        verify_release_claims(*self.fixture())

    def test_stale_ipa_hash_in_report_is_rejected(self):
        report, manifest, sums = self.fixture()
        report["sha256"] = "f" * 64
        with self.assertRaises(ValueError):
            verify_release_claims(report, manifest, sums)

    def test_stale_checksum_contents_are_rejected(self):
        report, manifest, sums = self.fixture()
        with self.assertRaises(ValueError):
            verify_release_claims(report, manifest, sums.replace("a" * 64, "f" * 64))

    def test_build_cannot_claim_real_vehicle_testing(self):
        report, manifest, sums = self.fixture()
        report["device_tested"] = True
        with self.assertRaises(ValueError):
            verify_release_claims(report, manifest, sums)
