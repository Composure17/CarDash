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
