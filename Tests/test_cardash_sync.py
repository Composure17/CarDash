import copy
import unittest

from Tools.cardash_sync import candidate_key, decide, record_result, select_ios_release


def release(tag, published, name, *, draft=False, prerelease=False, digest="sha256:" + "a" * 64):
    return {"id": 10, "tag_name": tag, "published_at": published, "draft": draft,
            "prerelease": prerelease, "html_url": "https://github.com/xmz28/CarWithin/releases/tag/" + tag,
            "assets": [{"id": 20, "name": name, "size": 123, "digest": digest,
                        "browser_download_url": "https://github.com/xmz28/CarWithin/releases/download/" + tag + "/" + name}]}


def candidate():
    return {
        "schema": 1, "integration_sha": "1" * 40,
        "upstreams": {
            "CarWithin": {"repository": "xmz28/CarWithin", "tag": "v1.0.9", "sha": "2" * 40,
                          "release_id": 10, "asset_id": 20, "asset_name": "CarWithin-1.0.9-unsigned.ipa",
                          "asset_url": "https://github.com/xmz28/CarWithin/releases/download/v1.0.9/CarWithin-1.0.9-unsigned.ipa",
                          "asset_sha256": "a" * 64, "asset_size": 123},
            "NinebotDash": {"repository": "zyfzsi/NinebotDash", "tag": "v1.6.4", "sha": "3" * 40,
                           "release_id": 11, "asset_id": 21, "asset_name": "NinebotDash-1.6.4-build27-unsigned.ipa",
                           "asset_url": "https://github.com/zyfzsi/NinebotDash/releases/download/v1.6.4/NinebotDash-1.6.4-build27-unsigned.ipa",
                           "asset_sha256": "b" * 64, "asset_size": 234}
        }
    }


class ReleaseSelectionTests(unittest.TestCase):
    def test_android_only_release_does_not_replace_ios(self):
        rows = [release("android-v1.1", "2026-12-04T00:00:00Z", "CarWithin-Android-1.1.apk"),
                release("v1.0.9", "2026-12-03T00:00:00Z", "CarWithin-1.0.9-unsigned.ipa")]
        self.assertEqual(select_ios_release(rows, "CarWithin")["tag_name"], "v1.0.9")

    def test_draft_and_prerelease_do_not_replace_stable(self):
        rows = [release("v2", "2026-12-05T00:00:00Z", "CarWithin-2-unsigned.ipa", draft=True),
                release("v1.1-beta", "2026-12-04T00:00:00Z", "CarWithin-1.1-beta-unsigned.ipa", prerelease=True),
                release("v1.0.9", "2026-12-03T00:00:00Z", "CarWithin-1.0.9-unsigned.ipa")]
        self.assertEqual(select_ios_release(rows, "CarWithin")["tag_name"], "v1.0.9")

    def test_missing_digest_blocks_newest_ios_release(self):
        rows = [release("v1.1", "2026-12-04T00:00:00Z", "CarWithin-1.1-unsigned.ipa", digest=None),
                release("v1.0.9", "2026-12-03T00:00:00Z", "CarWithin-1.0.9-unsigned.ipa")]
        with self.assertRaisesRegex(ValueError, "digest"):
            select_ios_release(rows, "CarWithin")

    def test_multiple_matching_ipa_assets_are_rejected(self):
        row = release("v1", "2026-12-03T00:00:00Z", "CarWithin-1-unsigned.ipa")
        row["assets"].append(dict(row["assets"][0], id=22, name="CarWithin-other-unsigned.ipa"))
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            select_ios_release([row], "CarWithin")


class CandidateStateTests(unittest.TestCase):
    def test_successful_candidate_is_skipped(self):
        c = candidate()
        state = record_result({}, c, "success", "https://github.com/Composure17/CarDash/actions/runs/1", 50)
        self.assertEqual(decide(c, state, False), "already-successful")

    def test_failed_candidate_is_not_rebuilt_until_explicit_retry(self):
        c = candidate()
        state = record_result({}, c, "failure", "run-1")
        self.assertEqual(decide(c, state, False), "previously-failed")
        self.assertEqual(decide(c, state, True), "build")

    def test_integration_fix_or_new_upstream_unlocks_failed_pair(self):
        c = candidate()
        state = record_result({}, c, "failure", "run-1")
        changed = copy.deepcopy(c)
        changed["integration_sha"] = "4" * 40
        self.assertEqual(decide(changed, state, False), "build")
        changed = copy.deepcopy(c)
        changed["upstreams"]["NinebotDash"]["sha"] = "5" * 40
        self.assertEqual(decide(changed, state, False), "build")

    def test_key_is_stable_across_runtime_metadata(self):
        c = candidate()
        changed = copy.deepcopy(c)
        changed["detected_at"] = "2026-12-04T00:00:00Z"
        changed["run_id"] = 99
        self.assertEqual(candidate_key(c), candidate_key(changed))

    def test_failed_candidate_keeps_last_success(self):
        c = candidate()
        state = record_result({}, c, "success", "run-1", 50)
        other = copy.deepcopy(c)
        other["integration_sha"] = "6" * 40
        updated = record_result(state, other, "failure", "run-2")
        self.assertEqual(updated["latest_success"]["release_id"], 50)
        self.assertEqual(updated["latest_success"]["candidate_key"], candidate_key(c))

    def test_invalid_status_does_not_create_success_state(self):
        with self.assertRaises(ValueError):
            record_result({}, candidate(), "running", "run-1")


if __name__ == "__main__":
    unittest.main()
