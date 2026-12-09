# Execution ledger

- User choice: public Composure17/CarDash, automatic stable-iOS upstream fusion, every 12 hours.
- Original repository and PRs preserved. New repo was created by user because connector has no create-repository API.
- Windows execution environment disconnected during preparation. Ruling: continue through GitHub APIs and use real GitHub Actions as the execution/test environment.
- Ruling: execute the previously selected implementation inline without another approval round.
- RED: 47121385738 failed because Tools.cardash_sync was absent. GREEN: 47121952249 passed initial release/state tests.
- RED: 47123504485 failed because Tools.complete_ipa was absent. Packaging regressions subsequently passed in 47124362286.
- RED: source preparation found four changed upstream anchors in 47123169112; current profile/branding/controller shutdown anchors were adapted and preparation passed in 47124362286.
- RED: 47124990098 failed for missing validate_release_manifest. Added verified publication recovery and tampered-asset rejection; current Python verification recorded in Actions.
- Integration baseline: CarWithin v1.0.9 / 427c759a3606bfe2c92074ccfc42b26967b80b0b; NinebotDash v1.6.4 / 775b15fefef3e9358bddaa9a07d9484a4f3552fc.
- Source design and code are stored in this Git repository; no personal secrets copied.
- Periodic workflow remains disabled pending whole-change review and first device-build verification.

## 2026-12-03 follow-up

- Whole-change review completed. Physical BLE disconnect barrier, accessory queue flush, interrupted publication recovery, independent candidate binding and actual IPA/report verification added.
- Local Python suite: 33 tests passed. Current Swift disconnect smoke and device build await GitHub runner results.
- Device build 47124362484 failed two upstream polling tests (four assertions); synchronization now waits for the original event sequence, retaining all assertions and production behavior.
- Corrected device build 47138680481 is queued as of 2026-12-03 23:41 Asia/Shanghai; no new complete IPA delivered yet.
- Cron configured as 17 */12 * * * (08:17 and 20:17 Asia/Shanghai). Publication remains gated by tests, build and artifact verification.
- Local socket restrictions blocked direct download. Reusable GitHub artifact file references work; local placement not confirmed.

## Verified first IPA

- Device build 47138680481: CarWithin/fusion 158 tests (2 skipped), NinebotDash 106 tests; zero failures; iPhoneOS arm64 Xcode build succeeded.
- macOS identity-import step failed; identical pinned public resources validated successfully on Linux in 47143254813. Packaging moved to Linux without relaxing checks.
- Recovery 47143822407: complete CarDash 1.3.0 build 1002; SHA256 a805a24fdcc99257a2d54a0a1f25574af0f0e8755c80d6e2b5b5af1f5fe344fe; device_tested=false, apple_authentication_tested=false.
- Owner explicitly authorized public distribution of the complete IPA including the unchanged public upstream private.x963 on 2026-12-03. Initial automatic approval rejection is resolved by this explicit authorization.
- Seed release 47144664800 reached publisher validation, then GitHub returned 403 creating the release. Official release API requires workflow-write for historical targets with differing workflow files. Publication tag now uses main; exact build provenance remains in candidate/source archive/release notes.
- Regression reproduced the 403 (RED); local suite after fix: 34 tests passed (GREEN).
- E:\codex_project\CarWithin\Download-CarDash.cmd and .ps1 created, PowerShell syntax checked; direct local download is blocked by this execution environment's socket restriction.

## Delivered

- Published complete prerelease 467993040: https://github.com/Composure17/CarDash/releases/tag/cardash-auto-df077988c17d587b . Publisher run 47145671204 succeeded; automation/state latest_success records it.
- Saved E:\codex_project\CarWithin\CarDash-1.3.0-build1002-unsigned.ipa (6544325 bytes), SHA256 a805a24fdcc99257a2d54a0a1f25574af0f0e8755c80d6e2b5b5af1f5fe344fe, plus adjacent verification JSON.
- Local revalidation: real iPhoneOS arm64 executable, unsigned archive, matching Bundle ID/version/build, certificate/private-key/public-point checks all passed.
- Direct socket transfer was unavailable. Authorized GitHub connector UTF-8 transfer objects delivered the exact published IPA; reconstructed bytes match the published digest. Temporary local transfer files removed.
- Latest current-code checks 47147120195 passed. Automatic workflow is active with the 12-hour schedule; an older pre-publisher-fix run may still be queued and does not establish a new successful release.
- One-off recovery, seed and delivery workflows are removed after successful delivery; the standard automatic updater, regression checks and manual build diagnostic remain.
- Limitations: unsigned test build; no actual vehicle/Apple authentication test performed. Structural upstream changes still require integration maintenance.

## 2026-12-04 latest upstream integration

- CarDash 1.4.0 build1209 published: https://github.com/Composure17/CarDash/releases/tag/cardash-auto-6ab9c2893deb29bb . Build/package/publish run 47358707506 succeeded.
- Exact source: integration 39a3c75676b003b8da88f0e68edf940c53b71484, CarWithin v1.0.10 / 0b625a8c8369e018be5f13c27a8c0042d56b155a, NinebotDash v1.6.5 / 54ef92718b3643ca88fb9c9adc2e2fa583be95e4.
- Validation: 34 Python regressions; 172 CarWithin/fusion tests (2 skipped), 124 NinebotDash tests; protocol smoke checks; iPhoneOS arm64 Xcode build; complete identity packaging and independent publisher validation passed.
- IPA SHA256 f929cd159364907633ab003eeaff7f922aaaaa2af09d07e50aa68499834a1a74 (7896028 bytes), unsigned, device_tested=false, apple_authentication_tested=false.
- Preserved upstream Wi-Fi auto-start and active/background native recovery. Fusion navigation no longer invents manual-stop suppression. Added cold-start-safe start/stop AppIntents and the unique cardash://start and cardash://stop URL scheme; all three AppIntent actions are present in the built metadata. OS-controlled unlock/background constraints and MZ130 behavior still need a device retest.
- Standard updater remains active every 12 hours; obsolete one-off pinned 1.3.1 workflow retired to prevent an old baseline from replacing the latest pair.

## 2026-12-06 check-only automation

- Upstream NinebotDash v1.6.6 failed preparation in run 47495214776: DashboardController credential-loading patch matched zero locations. No new IPA was published; the verified 1.4.0 build1209 remains current.
- Today NinebotDash v1.6.7 was published; CarWithin iOS remains v1.0.10. Scheduled checks 47565408834 and 47622952963 succeeded while build/package/publish were skipped for the prior failed candidate.
- At owner request, automatic compilation is paused for every upstream pair. The 12-hour lightweight check remains. Explicit boolean build_fusion defaults to false for manual and reusable workflows; compilation, packaging, publication and candidate uploads all require it. Push/schedule events cannot enable it. No macOS build is requested merely by a new release or integration commit.
- Manual workflow execution after compatibility review must explicitly enable build_fusion; retry_failed alone does not permit a build.

## 2026-12-06 credential adapter repaired without automatic compilation

- Added support for the complete manual-offline-key migration block introduced in NinebotDash 1.6.6/1.6.7. CarDash removes the independent key read and migration write together, retaining profile loading and the existing shared confirmed-key bridge. Unknown, duplicate or mixed key-loading layouts fail closed.
- All 39 local Python regressions passed, including five new migration/isolation regressions. Executed all controller, dashboard-view and BLE-settings production patches against the exact v1.6.7 files successfully.
- Reviewed target: CarWithin v1.0.10 / 0b625a8c8369e018be5f13c27a8c0042d56b155a plus NinebotDash v1.6.7 / b0044cc011259a944f7d490f93c77542aedfb5b4. Next build version is 1.4.1; no new complete IPA exists yet.
- Manual builds now run full source preparation on Linux before requesting a macOS runner. Automatic compilation remains disabled.
- Automatic approval review rejected a proposed one-off workflow that would build on push as inconsistent with the pause. The proposed workflow was removed before any repository update. Only the adapter, regressions, pin/version metadata, manual preflight and documentation are submitted; starting a complete build still requires explicit manual action.

## 2026-12-06 conditional restoration authorized

- Owner explicitly authorized restoring automatic builds if this code passes complete validation. A reviewed recovery run is permitted to enable automation only after successful verified publication.
- Runtime policy lives on automation/state and defaults to paused. A failed preparation/build/package result pauses every later upstream pair, not just the candidate that failed. A manually reviewed successful publication with enable_auto_after_success restores it without changing main or starting a redundant build.
- Linux preflight failures are retained as step outcomes; candidate upload and failure-state recording still run, while the macOS build requires a successful preflight. Existing successful releases with complete state skip publication-repair work.
- The recovery workflow is explicitly authorized for this validation; ordinary scheduled/push runs remain gated until success is recorded.

- Recovery preflight initially exposed missing ffmpeg on Linux; the dependency is now provisioned before source preparation.
- Full run 47667836664 passed all 172 CarWithin/fusion tests but failed one of 143 NinebotDash tests: the new gear test sampled immediately after the final gear reply and saw speed/gear counts 3/3. Gear telemetry is published before scheduling the next serial poll. The fusion test adapter now waits at most one second for a following speed poll and uses one immutable audited snapshot for both counters. Original strict speed-greater-than-gear and sub-second shift-latency assertions remain; production polling behavior is unchanged. Automatic builds correctly remained paused after this failure.

## 2026-12-09 latest upstream fusion

- Owner requested a newly fused IPA: CarWithin v1.1.0 / a4c926f8831bf954db70b84a8ff4d7e39862ba9b and NinebotDash v1.6.8 / 2de45ec838c373c1806227d4888041cf60fc8836. CarDash version 1.5.0.
- Replaced fragile project-generator text anchors with Python AST selection of the main frameworks, application target and project objects. Append NinebotDash package references while retaining existing OpenCfMotoCore links and preserving the widget target. Unknown or ambiguous shapes stop preparation.
- Connected upstream 1.1.0 start/stop AppIntents through the fusion root so tab handoff and cold-start routing remain consistent. Existing upstream Wi-Fi auto-start/reconnect logic is retained.
- All 54 local Python regressions passed. Production adapters matched the latest NinebotDash tests/controller/views. Actual upstream generator contains both required dependency sets after adaptation. Complete macOS build and IPA publication remain gated by the full pipeline.

- Full run 48224573681 passed 172 CarWithin/fusion tests (2 skipped) and all 162 NinebotDash tests, then exposed missing OrientationController references in the new phone-full-screen view. The helper lives in the excluded standalone NinebotDash app entry. Preparation now extracts the upstream orientation delegate/helper with original notices, omits the independent app/intent entry, and forwards the single CarDash AppDelegate orientation callback to that shared mask. Four extraction/isolation regressions and the exact upstream entry fixture pass locally.
