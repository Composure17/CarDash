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
