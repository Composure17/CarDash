#!/usr/bin/env python3
"""CarDash stable-release detection and isolated GitHub publishing. Standard library only."""
from __future__ import annotations

import argparse
import base64
import copy
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

UPSTREAMS = {"CarWithin": "xmz28/CarWithin", "NinebotDash": "zyfzsi/NinebotDash"}
STATE_BRANCH = "automation/state"
SHA = re.compile(r"^[0-9a-f]{40}$")
DIGEST = re.compile(r"^sha256:([0-9a-f]{64})$")
ROOT = Path(__file__).resolve().parents[1]


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def select_ios_release(releases, name):
    if name not in UPSTREAMS:
        raise ValueError("unknown upstream")
    options = []
    for item in releases:
        if item.get("draft") or item.get("prerelease"):
            continue
        assets = [a for a in item.get("assets", [])
                  if re.fullmatch(re.escape(name) + r"-[A-Za-z0-9._-]+-unsigned\.ipa", a.get("name", ""))]
        if assets:
            options.append((item, assets))
    if not options:
        raise ValueError("no stable iOS release for " + name)
    release, assets = max(options, key=lambda pair: pair[0].get("published_at") or "")
    if len(assets) != 1:
        raise ValueError("ambiguous iOS assets for " + name)
    if not DIGEST.fullmatch(assets[0].get("digest") or ""):
        raise ValueError("missing or invalid asset digest for " + name)
    result = copy.deepcopy(release)
    result["selected_asset"] = assets[0]
    return result


def validate_candidate(candidate):
    if candidate.get("schema") != 1 or not SHA.fullmatch(candidate.get("integration_sha", "")):
        raise ValueError("invalid integration revision")
    upstreams = candidate.get("upstreams", {})
    if set(upstreams) != set(UPSTREAMS):
        raise ValueError("invalid upstream set")
    for name, repo in UPSTREAMS.items():
        value = upstreams[name]
        if value.get("repository") != repo or not SHA.fullmatch(value.get("sha", "")):
            raise ValueError("invalid upstream revision")
        if not re.fullmatch(r"[0-9a-f]{64}", value.get("asset_sha256", "")):
            raise ValueError("invalid asset digest")
        if not isinstance(value.get("asset_size"), int) or not 0 < value["asset_size"] <= 128 * 1024 * 1024:
            raise ValueError("invalid asset size")
        url = urllib.parse.urlparse(value.get("asset_url", ""))
        if url.scheme != "https" or url.netloc != "github.com" or not url.path.startswith("/" + repo + "/releases/download/"):
            raise ValueError("invalid public asset URL")
        if urllib.parse.unquote(url.path.rsplit("/", 1)[-1]) != value.get("asset_name"):
            raise ValueError("asset name does not match URL")
    return candidate


def candidate_key(candidate):
    validate_candidate(candidate)
    stable = {key: candidate[key] for key in ("schema", "integration_sha", "upstreams")}
    return hashlib.sha256(json.dumps(stable, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def validate_binding(candidate, expected_key, expected_sha):
    if not expected_key or candidate_key(candidate) != expected_key:
        raise ValueError("candidate differs from independent detector output")
    if not expected_sha or candidate["integration_sha"] != expected_sha:
        raise ValueError("candidate integration revision differs from workflow revision")
    return candidate


def decide(candidate, state, retry=False):
    key = candidate_key(candidate)
    prior = state.get("attempts", {}).get(key)
    if prior and prior.get("status") == "success":
        return "already-successful"
    if prior and prior.get("status") == "failure" and not retry:
        return "previously-failed"
    if prior and prior.get("status") == "publication-interrupted" and prior.get("publication_attempts", 0) >= 3 and not retry:
        return "previously-failed"
    return "build"


def builds_allowed(state, manually_requested=False):
    return manually_requested is True or state.get("automatic_build_enabled") is True


def record_result(state, candidate, status, run_url, release_id=None, *, enable_auto_after_success=False):
    if status not in ("success", "failure", "publication-interrupted"):
        raise ValueError("invalid terminal status")
    if status == "success" and (not isinstance(release_id, int) or release_id <= 0):
        raise ValueError("successful result requires a release ID")
    result = copy.deepcopy(state)
    result["schema"] = 1
    key = candidate_key(candidate)
    attempt = {"candidate_key": key, "status": status, "run_url": run_url,
               "recorded_at": now(), "release_id": release_id}
    if status == "publication-interrupted":
        attempt["publication_attempts"] = result.get("attempts", {}).get(key, {}).get("publication_attempts", 0) + 1
    result.setdefault("attempts", {})[key] = attempt
    if status == "success":
        result["latest_success"] = copy.deepcopy(attempt)
        if enable_auto_after_success:
            result["automatic_build_enabled"] = True
    elif status == "failure":
        # Pause for every future upstream pair until a reviewed build succeeds.
        # A new release must not repeatedly retry a broken integration adapter.
        result["automatic_build_enabled"] = False
    if len(result["attempts"]) > 100:
        keep = sorted(result["attempts"], key=lambda k: result["attempts"][k]["recorded_at"])[-100:]
        result["attempts"] = {k: result["attempts"][k] for k in keep}
    return result


class GitHub:
    def __init__(self, repository, token=None):
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
            raise ValueError("invalid repository")
        self.repository = repository
        self.token = token or os.environ.get("GH_TOKEN", "")

    def call(self, method, path, data=None, *, binary=False):
        if path.startswith("https://uploads.github.com/"):
            parsed = urllib.parse.urlparse(path)
            if parsed.netloc != "uploads.github.com" or not parsed.path.startswith("/repos/" + self.repository + "/releases/"):
                raise ValueError("invalid upload URL")
            url = path
        else:
            if not path.startswith("/repos/"):
                raise ValueError("unsupported API path")
            if method != "GET" and not path.startswith("/repos/" + self.repository + "/"):
                raise ValueError("writes are restricted to CarDash repository")
            url = "https://api.github.com" + path
        payload = data if binary else (json.dumps(data).encode() if data is not None else None)
        headers = {"Accept": "application/vnd.github+json", "User-Agent": "CarDash-Autosync",
                   "X-GitHub-Api-Version": "2022-11-28"}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        if payload is not None:
            headers["Content-Type"] = "application/octet-stream" if binary else "application/json"
        attempts = 3 if method == "GET" else 1
        for attempt in range(attempts):
            try:
                request = urllib.request.Request(url, data=payload, headers=headers, method=method)
                with urllib.request.urlopen(request, timeout=60) as response:
                    body = response.read()
                    return json.loads(body) if body else {}
            except urllib.error.HTTPError as error:
                if error.code in (429, 500, 502, 503, 504) and attempt + 1 < attempts:
                    time.sleep(2 ** attempt)
                    continue
                raise

    def read_state(self):
        path = "/repos/" + self.repository + "/contents/state.json?ref=" + urllib.parse.quote(STATE_BRANCH, safe="")
        try:
            item = self.call("GET", path)
            return json.loads(base64.b64decode(item["content"])), item["sha"]
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return {"schema": 1, "attempts": {}}, None
            raise

    def write_state(self, state, previous_sha):
        ref = "/repos/" + self.repository + "/git/ref/heads/" + STATE_BRANCH
        try:
            self.call("GET", ref)
        except urllib.error.HTTPError as error:
            if error.code != 404:
                raise
            repo = self.call("GET", "/repos/" + self.repository)
            head = self.call("GET", "/repos/" + self.repository + "/git/ref/heads/" + repo["default_branch"])
            self.call("POST", "/repos/" + self.repository + "/git/refs",
                      {"ref": "refs/heads/" + STATE_BRANCH, "sha": head["object"]["sha"]})
        data = {"message": "Record CarDash automated build outcome", "branch": STATE_BRANCH,
                "content": base64.b64encode((json.dumps(state, indent=2) + "\n").encode()).decode()}
        if previous_sha:
            data["sha"] = previous_sha
        return self.call("PUT", "/repos/" + self.repository + "/contents/state.json", data)


def release_tag(candidate):
    return "cardash-auto-" + candidate_key(candidate)[:16]


def get_release(client, candidate):
    try:
        return client.call("GET", "/repos/" + client.repository + "/releases/tags/" + release_tag(candidate))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            for page in range(1, 51):
                releases = client.call("GET", "/repos/" + client.repository + "/releases?per_page=100&page=" + str(page))
                matches = [r for r in releases if r.get("tag_name") == release_tag(candidate)]
                if len(matches) > 1:
                    raise ValueError("ambiguous release tag")
                if matches:
                    return matches[0]
                if len(releases) < 100:
                    return None
            raise ValueError("release listing exceeded safe pagination limit")
        raise


def required_assets():
    return {"CarDash-unsigned.ipa", "CarDash-source.tar.gz", "candidate.json",
            "verification.json", "SHA256SUMS", "manifest.json"}


def complete_release(release):
    return bool(release and not release.get("draft")
                and required_assets() <= {a["name"] for a in release.get("assets", [])})


def validate_release_manifest(candidate, release, body):
    if not complete_release(release):
        raise ValueError("published release is incomplete")
    if not isinstance(body, bytes) or len(body) > 1024 * 1024:
        raise ValueError("invalid release manifest size")
    manifest = json.loads(body)
    if manifest.get("candidate_key") != candidate_key(candidate):
        raise ValueError("published candidate mismatch")
    files = manifest.get("files", {})
    if set(files) != required_assets() - {"manifest.json"}:
        raise ValueError("published asset set mismatch")
    assets = {a["name"]: a for a in release["assets"]}
    if len(assets) != len(release["assets"]):
        raise ValueError("duplicate published asset names")
    manifest_asset = assets["manifest.json"]
    if manifest_asset.get("digest") != "sha256:" + hashlib.sha256(body).hexdigest() or manifest_asset.get("size") != len(body):
        raise ValueError("manifest asset digest mismatch")
    for name, expected in files.items():
        if not re.fullmatch(r"[0-9a-f]{64}", expected.get("sha256", "")):
            raise ValueError("invalid published asset digest")
        if assets[name].get("digest") != "sha256:" + expected["sha256"] or assets[name].get("size") != expected.get("size"):
            raise ValueError("published asset changed: " + name)
    return release["id"]


def recover_published(client, candidate):
    release = get_release(client, candidate)
    if not complete_release(release):
        raise ValueError("cannot recover incomplete release")
    asset = next(a for a in release["assets"] if a["name"] == "manifest.json")
    url = urllib.parse.urlparse(asset["browser_download_url"])
    if url.scheme != "https" or url.netloc != "github.com" or not url.path.startswith("/" + client.repository + "/releases/download/"):
        raise ValueError("invalid published manifest URL")
    request = urllib.request.Request(asset["browser_download_url"], headers={"User-Agent": "CarDash-Autosync"})
    with urllib.request.urlopen(request, timeout=60) as response:
        body = response.read(1024 * 1024 + 1)
    return validate_release_manifest(candidate, release, body)


def detect(client, integration_sha, retry=False):
    if not SHA.fullmatch(integration_sha):
        raise ValueError("invalid integration SHA")
    candidate = {"schema": 1, "integration_sha": integration_sha, "upstreams": {}}
    for name, repo in UPSTREAMS.items():
        releases = client.call("GET", "/repos/" + repo + "/releases?per_page=50")
        release = select_ios_release(releases, name)
        tag = release["tag_name"]
        commit = client.call("GET", "/repos/" + repo + "/commits/" + urllib.parse.quote(tag, safe=""))
        asset = release["selected_asset"]
        candidate["upstreams"][name] = {
            "repository": repo, "tag": tag, "sha": commit["sha"], "release_id": release["id"],
            "asset_id": asset["id"], "asset_name": asset["name"],
            "asset_url": asset["browser_download_url"], "asset_sha256": DIGEST.fullmatch(asset["digest"]).group(1),
            "asset_size": asset["size"]}
    validate_candidate(candidate)
    state, _ = client.read_state()
    reason = decide(candidate, state, retry)
    if complete_release(get_release(client, candidate)) and reason != "already-successful":
        reason = "already-published"
    return candidate, reason


def hydrate(candidate):
    validate_candidate(candidate)
    for name, value in candidate["upstreams"].items():
        destination = ROOT / "Vendor" / name
        destination.mkdir(parents=True, exist_ok=True)
        def git(*args):
            subprocess.run(["git", "-C", str(destination), *args], check=True)
        if not (destination / ".git").exists():
            git("init")
            git("remote", "add", "origin", "https://github.com/" + value["repository"] + ".git")
        git("fetch", "--depth=1", "origin", value["sha"])
        git("checkout", "--detach", value["sha"])
        actual = subprocess.check_output(["git", "-C", str(destination), "rev-parse", "HEAD"], text=True).strip()
        if actual != value["sha"]:
            raise ValueError("upstream checkout mismatch")


def verify_release_claims(report, manifest, checksum_text):
    if report.get("device_tested") is not False or report.get("apple_authentication_tested") is not False:
        raise ValueError("unverified test build must not claim device or Apple authentication testing")
    if report.get("sha256") != manifest["files"]["CarDash-unsigned.ipa"]["sha256"]:
        raise ValueError("verification report IPA digest is stale")
    expected_sums = {name: item["sha256"] for name, item in manifest["files"].items() if name != "SHA256SUMS"}
    actual_sums = {}
    for line in checksum_text.splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  ([A-Za-z0-9_.-]+)", line)
        if not match or match[2] in actual_sums:
            raise ValueError("invalid release checksum file")
        actual_sums[match[2]] = match[1]
    if actual_sums != expected_sums:
        raise ValueError("release checksum file does not match uploaded files")


def validate_publish_files(directory, candidate):
    directory = Path(directory)
    manifest = json.loads((directory / "manifest.json").read_text())
    if manifest.get("candidate_key") != candidate_key(candidate):
        raise ValueError("artifact candidate mismatch")
    if set(manifest.get("files", {})) != required_assets() - {"manifest.json"}:
        raise ValueError("incomplete artifact set")
    for name, expected in manifest["files"].items():
        path = directory / name
        if path.is_symlink() or not path.is_file():
            raise ValueError("missing or unsafe release artifact")
        body = path.read_bytes()
        if len(body) != expected["size"] or hashlib.sha256(body).hexdigest() != expected["sha256"]:
            raise ValueError("artifact hash mismatch: " + name)
    saved = json.loads((directory / "candidate.json").read_text())
    if candidate_key(saved) != candidate_key(candidate):
        raise ValueError("saved candidate mismatch")
    report = json.loads((directory / "verification.json").read_text())
    if report.get("candidate_key") != candidate_key(candidate) or report.get("signed") is not False:
        raise ValueError("invalid verification report")
    if report.get("validation") != {"key_matches_certificate": True, "x963_point_matches": True, "chain_contains_leaf": True}:
        raise ValueError("identity verification did not pass")
    if report.get("executable_unchanged") is not True or report.get("archive_integrity") != "passed":
        raise ValueError("IPA integrity verification did not pass")
    verify_release_claims(report, manifest, (directory / "SHA256SUMS").read_text())
    # Publisher runs trusted code and independently rechecks the actual device IPA.
    try:
        from .complete_ipa import BUNDLE_ID, inspect_ipa, read_identity, validate_identity, download_donor
    except ImportError:
        from complete_ipa import BUNDLE_ID, inspect_ipa, read_identity, validate_identity, download_donor
    import tempfile
    details = inspect_ipa(directory / "CarDash-unsigned.ipa")
    if details["info"].get("CFBundleIdentifier") != BUNDLE_ID:
        raise ValueError("published IPA Bundle ID mismatch")
    if details["info"].get("CFBundleShortVersionString") != report.get("version") or details["info"].get("CFBundleVersion") != report.get("build"):
        raise ValueError("published IPA version mismatch")
    actual_resources = read_identity(directory / "CarDash-unsigned.ipa", details)
    if validate_identity(actual_resources) != report["validation"]:
        raise ValueError("published identity validation mismatch")
    with tempfile.TemporaryDirectory() as temp:
        donor = download_donor(candidate, Path(temp) / "donor.ipa")
        if actual_resources != read_identity(donor, inspect_ipa(donor, allow_signed=True)):
            raise ValueError("published resources differ from pinned public donor")
    return manifest


def publish(client, candidate, directory):
    manifest = validate_publish_files(directory, candidate)
    existing = get_release(client, candidate)
    if complete_release(existing):
        expected = dict(manifest["files"])
        expected["manifest.json"] = {"sha256": hashlib.sha256((Path(directory) / "manifest.json").read_bytes()).hexdigest()}
        for asset in existing["assets"]:
            if asset["name"] in expected and asset.get("digest") != "sha256:" + expected[asset["name"]]["sha256"]:
                raise ValueError("published asset changed; refusing replacement")
        return existing["id"]
    if existing and not existing.get("draft"):
        raise ValueError("published release is incomplete; refusing overwrite")
    ownership = "CarDash-Candidate-SHA256: " + candidate_key(candidate)
    if existing:
        if existing.get("tag_name") != release_tag(candidate) or ownership not in existing.get("body", ""):
            raise ValueError("unrecognized candidate draft; refusing replacement")
        client.call("DELETE", "/repos/" + client.repository + "/releases/" + str(existing["id"]))
        existing = None
    versions = " + ".join(name + " " + value["tag"] for name, value in candidate["upstreams"].items())
    base = "/repos/" + client.repository + "/releases"
    release = existing or client.call("POST", base, {
        # GITHUB_TOKEN cannot create/update a release whose target has different
        # workflow files from the default branch. The publication tag is a catalog
        # marker; candidate.json and the exact source archive identify the build.
        "tag_name": release_tag(candidate), "target_commitish": "main",
        "name": "CarDash auto · " + versions, "draft": True, "prerelease": True,
        "body": ownership + "\n\n自动融合测试版；未签名，需自行签名并实车验证。\n\n" + versions
                + "\n\n实际构建提交：" + candidate["integration_sha"]
                + "\n发布标签指向发布时的 main；准确构建源码以附件源码包和 candidate.json 为准。"
                + "\n\n源码、校验值和验证报告见附件。构建通过不代表所有仪表已通过实车测试。"})
    assets = {a["name"]: a for a in release.get("assets", [])}
    for name in sorted(required_assets()):
        body = (Path(directory) / name).read_bytes()
        digest = "sha256:" + hashlib.sha256(body).hexdigest()
        if name in assets:
            if assets[name].get("digest") != digest or assets[name].get("size") != len(body):
                raise ValueError("draft asset differs; refusing replacement")
            continue
        url = "https://uploads.github.com/repos/" + client.repository + "/releases/" + str(release["id"]) + "/assets?name=" + urllib.parse.quote(name)
        client.call("POST", url, body, binary=True)
    final = client.call("PATCH", base + "/" + str(release["id"]), {"draft": False, "prerelease": True, "make_latest": "false"})
    if not complete_release(final):
        raise ValueError("release finalization missing assets")
    return final["id"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["detect", "hydrate", "finish"])
    parser.add_argument("--repository", default=os.environ.get("GITHUB_REPOSITORY", "Composure17/CarDash"))
    parser.add_argument("--candidate", type=Path, default=Path("candidate.json"))
    parser.add_argument("--integration-sha", default=os.environ.get("GITHUB_SHA", ""))
    parser.add_argument("--retry", action="store_true")
    parser.add_argument("--allow-build", action="store_true")
    parser.add_argument("--enable-auto-after-success", action="store_true",
                        default=os.environ.get("CARDASH_ENABLE_AUTO_AFTER_SUCCESS") == "true")
    parser.add_argument("--result", default="failure")
    parser.add_argument("--artifacts", type=Path, default=Path("release"))
    parser.add_argument("--expected-key", default=os.environ.get("CARDASH_EXPECTED_KEY", ""))
    parser.add_argument("--expected-sha", default=os.environ.get("GITHUB_SHA", ""))
    args = parser.parse_args()
    if args.command == "detect":
        client = GitHub(args.repository)
        candidate, reason = detect(client, args.integration_sha, args.retry)
        policy_state, _ = client.read_state()
        allow_build = builds_allowed(policy_state, args.allow_build)
        args.candidate.write_text(json.dumps(candidate, indent=2) + "\n")
        output = os.environ.get("GITHUB_OUTPUT")
        if output:
            with open(output, "a") as stream:
                stream.write("build=" + str(reason == "build").lower() + "\n")
                stream.write("repair=" + str(reason == "already-published").lower() + "\n")
                stream.write("candidate_key=" + candidate_key(candidate) + "\n")
                stream.write("allow_build=" + str(allow_build).lower() + "\n")
        print(json.dumps({"decision": reason, "builds_allowed": allow_build, "candidate": candidate}, indent=2))
    elif args.command == "hydrate":
        candidate = json.loads(args.candidate.read_text())
        if args.expected_key:
            validate_binding(candidate, args.expected_key, args.expected_sha)
        hydrate(candidate)
    else:
        candidate = json.loads(args.candidate.read_text())
        validate_binding(candidate, args.expected_key, args.expected_sha)
        client = GitHub(args.repository)
        release_id = None
        outcome = "publication-interrupted" if args.result in ("success", "published") else "failure"
        try:
            if args.result == "success":
                release_id = publish(client, candidate, args.artifacts)
                outcome = "success"
            elif args.result == "published":
                release_id = recover_published(client, candidate)
                outcome = "success"
        finally:
            state, sha = client.read_state()
            run = "https://github.com/" + args.repository + "/actions/runs/" + os.environ.get("GITHUB_RUN_ID", "")
            client.write_state(record_result(state, candidate, outcome, run, release_id,
                                            enable_auto_after_success=args.enable_auto_after_success), sha)
        if outcome != "success":
            raise SystemExit("Build failed; last successful release was preserved.")
        print("Published prerelease ID", release_id)


if __name__ == "__main__":
    main()
