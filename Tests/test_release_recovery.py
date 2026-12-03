import copy
import hashlib
import json
import unittest

from Tools.cardash_sync import candidate_key, required_assets, validate_release_manifest
from test_cardash_sync import candidate


def fixture():
    c = candidate()
    files = {name: {"sha256": "c" * 64, "size": 123} for name in required_assets() - {"manifest.json"}}
    manifest = {"schema": 1, "candidate_key": candidate_key(c), "files": files}
    body = json.dumps(manifest).encode()
    assets = [{"name": name, "digest": "sha256:" + item["sha256"], "size": item["size"]} for name, item in files.items()]
    assets.append({"name": "manifest.json", "digest": "sha256:" + hashlib.sha256(body).hexdigest(), "size": len(body)})
    return c, {"id": 50, "draft": False, "assets": assets}, body


class PublishedRecoveryTests(unittest.TestCase):
    def test_published_release_can_repair_state_without_rebuilding(self):
        c, release, body = fixture()
        self.assertEqual(validate_release_manifest(c, release, body), 50)

    def test_replaced_asset_cannot_be_accepted_as_last_success(self):
        c, release, body = fixture()
        release["assets"][0]["digest"] = "sha256:" + "d" * 64
        with self.assertRaisesRegex(ValueError, "asset"):
            validate_release_manifest(c, release, body)

    def test_wrong_candidate_manifest_is_rejected(self):
        c, release, body = fixture()
        c["integration_sha"] = "7" * 40
        with self.assertRaisesRegex(ValueError, "candidate"):
            validate_release_manifest(c, release, body)

    def test_missing_asset_is_not_a_completed_publication(self):
        c, release, body = fixture()
        release["assets"] = release["assets"][1:]
        with self.assertRaises(ValueError):
            validate_release_manifest(c, release, body)


if __name__ == "__main__":
    unittest.main()
