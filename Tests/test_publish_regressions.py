import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

from Tools.cardash_sync import candidate_key, detect, get_release, publish, record_result, validate_binding, validate_publish_files
from test_cardash_sync import candidate, release


class FakeAPI:
    repository = "Composure17/CarDash"

    def __init__(self, candidate_value=None, *, existing=None, failed=False):
        self.candidate = candidate_value or candidate()
        self.existing = existing
        self.deleted = []
        self.records = {}
        self.failed = failed

    def read_state(self):
        state = record_result({}, self.candidate, "failure", "run-1") if self.failed else {}
        return state, None

    def call(self, method, path, data=None, *, binary=False):
        if method == "GET" and "/releases/tags/" in path:
            if self.existing and not self.existing["draft"]:
                return self.existing
            raise urllib.error.HTTPError(path, 404, "not found", {}, None)
        if method == "GET" and path.endswith("/releases?per_page=100&page=1"):
            return [self.existing] if self.existing else []
        if method == "GET" and path.endswith("/releases?per_page=50"):
            name = "CarWithin" if "/xmz28/" in path else "NinebotDash"
            value = self.candidate["upstreams"][name]
            r = release(value["tag"], "2026-12-03T00:00:00Z", value["asset_name"],
                        digest="sha256:" + value["asset_sha256"])
            r["id"] = value["release_id"]
            r["assets"][0].update(id=value["asset_id"], size=value["asset_size"], browser_download_url=value["asset_url"])
            return [r]
        if method == "GET" and "/commits/" in path:
            name = "CarWithin" if "/xmz28/" in path else "NinebotDash"
            return {"sha": self.candidate["upstreams"][name]["sha"]}
        if method == "DELETE":
            if not self.existing or not self.existing["draft"]:
                raise AssertionError("must never delete published release")
            self.deleted.append(self.existing["id"])
            self.existing = None
            return {}
        if method == "POST" and path.endswith("/releases"):
            self.existing = dict(data, id=99, assets=[])
            return self.existing
        if method == "POST" and binary:
            from urllib.parse import parse_qs, urlparse
            name = parse_qs(urlparse(path).query)["name"][0]
            self.existing["assets"].append({"name": name, "size": len(data), "digest": "sha256:" + hashlib.sha256(data).hexdigest()})
            return self.existing["assets"][-1]
        if method == "PATCH":
            self.existing.update(data)
            return self.existing
        raise AssertionError((method, path))


class PublishRegressionTests(unittest.TestCase):
    def test_release_permissions_do_not_require_workflow_write_for_old_build(self):
        class DefaultBranchOnlyAPI(FakeAPI):
            def call(self, method, path, data=None, *, binary=False):
                if method == "POST" and path.endswith("/releases") and data["target_commitish"] != "main":
                    raise urllib.error.HTTPError(path, 403, "workflow write permission required", {}, None)
                return super().call(method, path, data, binary=binary)
        c = candidate()
        api = DefaultBranchOnlyAPI(c)
        with tempfile.TemporaryDirectory() as folder:
            from Tools.cardash_sync import required_assets
            for name in required_assets():
                (Path(folder) / name).write_bytes(b"verified immutable build")
            with patch("Tools.cardash_sync.validate_publish_files", return_value={"files": {}}):
                self.assertEqual(publish(api, c, folder), 99)
        self.assertIn(c["integration_sha"], api.existing["body"])

    def test_publisher_requires_detector_key_and_immutable_integration_sha(self):
        c = candidate()
        with self.assertRaisesRegex(ValueError, "detector"):
            validate_binding(c, "0" * 64, c["integration_sha"])
        with self.assertRaisesRegex(ValueError, "revision"):
            validate_binding(c, candidate_key(c), "9" * 40)

    def test_draft_pending_tag_is_found_through_release_listing(self):
        c = candidate()
        draft = {"id": 31, "draft": True, "tag_name": "cardash-auto-" + candidate_key(c)[:16], "assets": []}
        self.assertEqual(get_release(FakeAPI(c, existing=draft), c)["id"], 31)

    def test_published_recovery_is_checked_before_terminal_failed_marker(self):
        c = candidate()
        from Tools.cardash_sync import required_assets
        existing = {"id": 50, "draft": False, "tag_name": "cardash-auto-" + candidate_key(c)[:16],
                    "assets": [{"name": n} for n in required_assets()]}
        _, reason = detect(FakeAPI(c, existing=existing, failed=True), c["integration_sha"])
        self.assertEqual(reason, "already-published")

    def test_completed_success_does_not_repeat_publication_repair(self):
        c = candidate()
        from Tools.cardash_sync import required_assets
        existing = {"id": 50, "draft": False, "tag_name": "cardash-auto-" + candidate_key(c)[:16],
                    "assets": [{"name": n} for n in required_assets()]}
        api = FakeAPI(c, existing=existing)
        api.read_state = lambda: (record_result({}, c, "success", "run-1", 50), None)
        _, reason = detect(api, c["integration_sha"])
        self.assertEqual(reason, "already-successful")

    def test_new_verified_build_replaces_only_its_incomplete_draft(self):
        c = candidate()
        draft = {"id": 31, "draft": True, "tag_name": "cardash-auto-" + candidate_key(c)[:16],
                 "body": "CarDash-Candidate-SHA256: " + candidate_key(c),
                 "assets": [{"name": "CarDash-unsigned.ipa", "size": 2, "digest": "sha256:" + "d" * 64}]}
        api = FakeAPI(c, existing=draft)
        with tempfile.TemporaryDirectory() as folder:
            from Tools.cardash_sync import required_assets
            for name in required_assets():
                (Path(folder) / name).write_bytes(b"new verified build")
            with patch("Tools.cardash_sync.validate_publish_files", return_value={"files": {}}):
                self.assertEqual(publish(api, c, folder), 99)
        self.assertEqual(api.deleted, [31])
        self.assertFalse(api.existing["draft"])


if __name__ == "__main__":
    unittest.main()
