#!/usr/bin/env python3
"""Restore public upstream identity resources and verify a complete unsigned CarDash IPA."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import io
from pathlib import Path, PurePosixPath
import plistlib
import re
import shutil
import stat
import struct
import subprocess
import tarfile
import urllib.request
import zipfile

try:
    from .cardash_sync import ROOT, candidate_key, validate_candidate
except ImportError:
    from cardash_sync import ROOT, candidate_key, validate_candidate

RESOURCES = ("certificate.p7b", "leaf.cer", "private.x963")
BUNDLE_ID = "local.lok.ridescreen.fusion"


def inspect_ipa(path, *, allow_signed=False):
    with zipfile.ZipFile(path) as archive:
        items = archive.infolist()
        if len(items) > 20000 or sum(i.file_size for i in items) > 512 * 1024 * 1024:
            raise ValueError("IPA exceeds size limits")
        names = [i.filename for i in items]
        if len(names) != len(set(names)):
            raise ValueError("duplicate archive path")
        for entry in items:
            value = PurePosixPath(entry.filename)
            if value.is_absolute() or ".." in value.parts or "\\" in entry.filename or stat.S_ISLNK(entry.external_attr >> 16):
                raise ValueError("unsafe archive path")
            if entry.flag_bits & 1:
                raise ValueError("encrypted archive entry")
            if not allow_signed and ("_CodeSignature" in value.parts or value.name in ("embedded.mobileprovision", "CodeResources")):
                raise ValueError("signing material in unsigned IPA")
        infos = [n for n in names if n.startswith("Payload/") and n.count("/") == 2 and n.endswith(".app/Info.plist")]
        if len(infos) != 1:
            raise ValueError("IPA must contain one application")
        prefix = infos[0].rsplit("/", 1)[0] + "/"
        info = plistlib.loads(archive.read(infos[0]))
        if info.get("CFBundleSupportedPlatforms") != ["iPhoneOS"]:
            raise ValueError("expected iPhoneOS device application")
        executable = info.get("CFBundleExecutable", "")
        if not isinstance(executable, str) or not executable or executable in (".", "..") or "/" in executable or "\\" in executable:
            raise ValueError("invalid executable path")
        binary = archive.read(prefix + executable)
        if len(binary) < 32 or struct.unpack("<II", binary[:8]) != (0xfeedfacf, 0x0100000c):
            raise ValueError("expected arm64 device Mach-O executable")
        _, _, _, filetype, count, command_bytes, _, _ = struct.unpack("<8I", binary[:32])
        if filetype != 2:
            raise ValueError("Mach-O is not an executable")
        if not 0 < count <= 1024 or command_bytes > len(binary) - 32:
            raise ValueError("invalid Mach-O load commands")
        offset, end, device_platform = 32, 32 + command_bytes, False
        for _ in range(count):
            if offset + 8 > end:
                raise ValueError("truncated Mach-O command")
            command, size = struct.unpack("<II", binary[offset:offset + 8])
            if size < 8 or size % 8 or offset + size > end:
                raise ValueError("invalid Mach-O command size")
            if command == 0x32:
                if size < 24:
                    raise ValueError("invalid platform command")
                platform, _, _, tools = struct.unpack("<4I", binary[offset + 8:offset + 24])
                if platform != 2 or size < 24 + tools * 8:
                    raise ValueError("Mach-O platform is not iOS device")
                device_platform = True
            elif command == 0x25:
                device_platform = True
            elif command == 0x1d and not allow_signed:
                raise ValueError("code signature in unsigned Mach-O")
            offset += size
        if offset != end or not device_platform:
            raise ValueError("missing or invalid iOS device platform")
        if archive.testzip() is not None:
            raise ValueError("IPA archive integrity failure")
        return {"prefix": prefix, "info": info, "executable": executable,
                "executable_sha256": hashlib.sha256(binary).hexdigest()}


def read_identity(path, details):
    with zipfile.ZipFile(path) as archive:
        result = {}
        for name in RESOURCES:
            full = details["prefix"] + name
            try:
                item = archive.getinfo(full)
            except KeyError as error:
                raise ValueError("missing identity resource: " + name) from error
            if not 0 < item.file_size <= 65536:
                raise ValueError("invalid identity resource size")
            result[name] = archive.read(item)
        return result


def validate_identity(resources):
    key = resources["private.x963"]
    if len(key) != 97 or key[0] != 4:
        raise ValueError("invalid identity private-key encoding")
    openssl = shutil.which("openssl")
    if not openssl:
        raise ValueError("OpenSSL is required")
    def run(arguments, data):
        try:
            return subprocess.run([openssl, *arguments], input=data, capture_output=True, check=True, timeout=20).stdout
        except subprocess.SubprocessError as error:
            raise ValueError("identity certificate validation failed") from error
    sec1 = bytes.fromhex("30310201010420") + key[65:] + bytes.fromhex("a00a06082a8648ce3d030107")
    derived = run(["pkey", "-inform", "DER", "-pubout", "-outform", "DER"], sec1)
    cert_pem = run(["x509", "-inform", "DER", "-pubkey", "-noout"], resources["leaf.cer"])
    cert_public = run(["pkey", "-pubin", "-outform", "DER"], cert_pem)
    if derived != cert_public or derived[-65:] != key[:65]:
        raise ValueError("identity certificate and private key mismatch")
    chain = run(["pkcs7", "-inform", "DER", "-print_certs"], resources["certificate.p7b"])
    certificates = [base64.b64decode(b) for b in re.findall(
        b"-----BEGIN CERTIFICATE-----([A-Za-z0-9+/=\r\n]+)-----END CERTIFICATE-----", chain)]
    if resources["leaf.cer"] not in certificates:
        raise ValueError("identity chain does not include leaf")
    return {"key_matches_certificate": True, "x963_point_matches": True, "chain_contains_leaf": True}


def complete_ipa(donor, build, output, expected_sha256):
    donor, build, output = Path(donor), Path(build), Path(output)
    if output.exists():
        raise FileExistsError("output already exists")
    if hashlib.sha256(donor.read_bytes()).hexdigest() != expected_sha256:
        raise ValueError("donor SHA-256 mismatch")
    source = inspect_ipa(donor, allow_signed=True)
    target = inspect_ipa(build)
    if target["info"].get("CFBundleIdentifier") != BUNDLE_ID:
        raise ValueError("unexpected CarDash Bundle ID")
    resources = read_identity(donor, source)
    validation = validate_identity(resources)
    with zipfile.ZipFile(build) as archive:
        if any(target["prefix"] + n in archive.namelist() for n in RESOURCES):
            raise ValueError("build already contains identity resources")
        output.parent.mkdir(parents=True, exist_ok=True)
        try:
            with output.open("xb") as stream, zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as result:
                for entry in archive.infolist():
                    if entry.filename.startswith(target["prefix"] + "_CodeSignature/"):
                        continue
                    if entry.filename in (target["prefix"] + "embedded.mobileprovision", target["prefix"] + "CodeResources"):
                        continue
                    body = archive.read(entry)
                    if entry.filename == target["prefix"] + "Info.plist":
                        info = dict(target["info"], CFBundleDisplayName="CarDash", CFBundleName="CarDash")
                        body = plistlib.dumps(info, fmt=plistlib.FMT_BINARY)
                    result.writestr(entry, body)
                for name, value in resources.items():
                    item = zipfile.ZipInfo(target["prefix"] + name)
                    item.create_system = 3
                    item.external_attr = (stat.S_IFREG | 0o644) << 16
                    result.writestr(item, value, compress_type=zipfile.ZIP_DEFLATED)
            actual = inspect_ipa(output)
            if actual["executable_sha256"] != target["executable_sha256"]:
                raise ValueError("completion modified the executable")
            if read_identity(output, actual) != resources:
                raise ValueError("completion modified identity resources")
        except Exception:
            output.unlink(missing_ok=True)
            raise
    return {"bundle_id": BUNDLE_ID, "version": actual["info"].get("CFBundleShortVersionString"),
            "build": actual["info"].get("CFBundleVersion"), "signed": False, "device_tested": False,
            "apple_authentication_tested": False, "executable_unchanged": True, "validation": validation,
            "archive_integrity": "passed", "sha256": hashlib.sha256(output.read_bytes()).hexdigest()}


def download_donor(candidate, destination):
    value = validate_candidate(candidate)["upstreams"]["CarWithin"]
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(value["asset_url"], headers={"User-Agent": "CarDash-Autosync"})
    digest = hashlib.sha256()
    total = 0
    try:
        with urllib.request.urlopen(request, timeout=60) as response, destination.open("wb") as stream:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > value["asset_size"] or total > 128 * 1024 * 1024:
                    raise ValueError("donor download exceeds expected size")
                digest.update(chunk)
                stream.write(chunk)
        if total != value["asset_size"] or digest.hexdigest() != value["asset_sha256"]:
            raise ValueError("donor SHA-256 or size mismatch")
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    return destination


def make_source_archive(output, candidate):
    output = Path(output)
    files = subprocess.check_output(["git", "-C", str(ROOT), "ls-files", "-z"]).decode().split("\0")
    with tarfile.open(output, "w:gz") as archive:
        lock = (json.dumps(candidate, indent=2) + "\n").encode()
        entry = tarfile.TarInfo("CarDash-source/SOURCE-LOCK.json")
        entry.size = len(lock)
        entry.mode = 0o644
        archive.addfile(entry, io.BytesIO(lock))
        for relative in files:
            if not relative:
                continue
            path = ROOT / relative
            if path.is_file() and not path.is_symlink():
                archive.add(path, arcname="CarDash-source/" + relative, recursive=False)
        for name in ("CarWithin", "NinebotDash"):
            base = ROOT / "Vendor" / name
            for path in sorted(base.rglob("*")):
                relative = path.relative_to(base)
                if any(p in (".git", "build", ".build", "BundledIdentity", "AndroidApp", "android") for p in relative.parts):
                    continue
                if path.is_file() and not path.is_symlink() and path.name not in RESOURCES:
                    archive.add(path, arcname="CarDash-source/Vendor/" + name + "/" + relative.as_posix(), recursive=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", type=Path, default=Path("candidate.json"))
    parser.add_argument("--build", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("release"))
    args = parser.parse_args()
    candidate = validate_candidate(json.loads(args.candidate.read_text()))
    args.output.mkdir(parents=True, exist_ok=True)
    donor = download_donor(candidate, ROOT / "build/donor.ipa")
    ipa = args.output / "CarDash-unsigned.ipa"
    report = complete_ipa(donor, args.build, ipa, candidate["upstreams"]["CarWithin"]["asset_sha256"])
    report["candidate_key"] = candidate_key(candidate)
    (args.output / "candidate.json").write_text(json.dumps(candidate, indent=2) + "\n")
    (args.output / "verification.json").write_text(json.dumps(report, indent=2) + "\n")
    make_source_archive(args.output / "CarDash-source.tar.gz", candidate)
    names = ["CarDash-unsigned.ipa", "CarDash-source.tar.gz", "candidate.json", "verification.json"]
    checksums = "".join(hashlib.sha256((args.output / name).read_bytes()).hexdigest() + "  " + name + "\n" for name in names)
    (args.output / "SHA256SUMS").write_text(checksums)
    names.append("SHA256SUMS")
    manifest = {"schema": 1, "candidate_key": candidate_key(candidate), "files": {
        name: {"sha256": hashlib.sha256((args.output / name).read_bytes()).hexdigest(),
               "size": (args.output / name).stat().st_size} for name in names}}
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
