#!/usr/bin/env python3
"""Restore the previously verified public upstream identity locally, never in delivery logs."""
import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "Tools"))
from complete_ipa import inspect_ipa, read_identity


def finish(build, donor, donor_verification, expected_donor_sha256, output):
    donor_report = json.loads(donor_verification.read_text(encoding="utf-8"))
    actual_donor = hashlib.sha256(donor.read_bytes()).hexdigest()
    if actual_donor != expected_donor_sha256 or donor_report["sha256"] != actual_donor:
        raise ValueError("Previously verified donor digest mismatch")
    expected_validation = {"key_matches_certificate": True, "x963_point_matches": True, "chain_contains_leaf": True}
    if donor_report.get("validation") != expected_validation:
        raise ValueError("Donor lacks previously verified certificate/key evidence")
    source = inspect_ipa(donor)
    resources = read_identity(donor, source)
    target = inspect_ipa(build)
    if target["info"].get("CFBundleIdentifier") != "local.lok.hondaplay":
        raise ValueError("Unexpected target application")
    with zipfile.ZipFile(build) as original, zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED) as package:
        for name in resources:
            if target["prefix"] + name in original.namelist():
                raise ValueError("Build already contains identity resources")
        for entry in original.infolist():
            package.writestr(entry, original.read(entry))
        for name, data in resources.items():
            package.writestr(target["prefix"] + name, data)
    verified = inspect_ipa(output)
    if verified["executable_sha256"] != target["executable_sha256"]:
        raise ValueError("Executable changed during local completion")
    with zipfile.ZipFile(output) as package:
        for name, data in resources.items():
            if package.read(target["prefix"] + name) != data:
                raise ValueError("Identity copy mismatch")
    report = json.loads(build.with_suffix(".verification.json").read_text(encoding="utf-8"))
    report.update(ipa=output.name, sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
        identity_status="present; copied locally from previously verified public upstream resources",
        donor_sha256=actual_donor, validation_inherited_from_verified_donor=expected_validation,
        executable_unchanged=True, signed=False)
    output.with_suffix(".verification.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(output), "bytes": output.stat().st_size, "sha256": report["sha256"],
                      "bundle_id": target["info"]["CFBundleIdentifier"], "name": target["info"]["CFBundleDisplayName"]}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ["build", "donor", "donor-verification", "output"]:
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--expected-donor-sha256", required=True)
    args = parser.parse_args()
    finish(args.build, args.donor, args.donor_verification, args.expected_donor_sha256, args.output)
