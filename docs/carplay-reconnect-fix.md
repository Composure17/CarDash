# CarPlay reconnect after leaving the vehicle

Historical 1.3.1 implementation note. Superseded by verified CarDash 1.4.0 build1209 (CarWithin 1.0.10 + NinebotDash 1.6.5), run 47358707506. The latest adapter preserves upstream recovery in progress and distinguishes mode handoff from manual stop. Use the standard automatic updater for current releases; the one-off pinned baseline workflow is retired.

Target: MZ130 / Ninebot 4.3-inch, existing CarWithin 1.0.9 + NinebotDash 1.6.4 integration.

The upstream receiver suppresses automatic start after stopping, keyed by output mode/local IP/target. Its Wi-Fi path callback refreshed labels but did not retain a disconnected event. Foreground polling can miss the disconnected interval while the app is suspended, so returning with the same IP can retain the stopped session. A vehicle exit also clears BLE session intent; the old receiver must be rebuilt after a proven new network session.

The fix captures Wi-Fi path loss in the path callback and retains it until foreground code sees an available network with instrument auto-start enabled. On Ninebot 4.3-inch only, it then releases the old receiver/BLE request and clears the old suppression key before the normal instrument detection handshake. A manual stop or vehicle exit on the same continuously connected Wi-Fi remains respected. Disabled auto-start is respected. Force-quitting the iOS app cannot be remedied by this change.

Validation:
- 34 Python regressions passed locally and in GitHub Actions.
- All four new receiver patch anchors matched the pinned CarWithin 1.0.9 source.
- Eight standalone Swift event-sequence checks passed in Actions run 47328756352.
- Three Swift XCTest scenarios are part of the full app build gate.
- Full device build and packaging: https://github.com/Composure17/CarDash/actions/runs/47328756297 (pending when this note was written).

Device retest:
1. Keep the existing final Bundle ID and compatible signing identity when installing over the current CarDash.
2. Enable instrument auto-start in the CarPlay connection settings; enable vehicle BLE wake if needed.
3. Connect and start once. Leave without pressing stop; confirm instrument Wi-Fi actually disconnects.
4. Rejoin instrument Wi-Fi and open the CarPlay page in the foreground.
5. Look for the recovery log followed by normal instrument probing/start. If it fails, export the CarPlay log spanning departure and return, including any vehicle exit (0xFF) messages.

This is a code-confirmed failure path, not proof of which vehicle packet caused the user's reported message. Hardware validation remains required.

## Completed verification and delivery (2026-12-04)

- Run 47328756297 succeeded through detection, iPhoneOS compilation, Linux completion and publication.
- Core/fusion Swift suite: 161 tests, 2 skipped, zero failures; all 3 new Wi-Fi recovery scenarios passed. NinebotDash suite: 106 tests, zero failures. Python suite: 34 tests passed; standalone Wi-Fi smoke: 8 checks passed.
- Released CarDash 1.3.1 build 1101: https://github.com/Composure17/CarDash/releases/tag/cardash-auto-019a2c6eeae27b84 . This focused fix keeps CarWithin 1.0.9 + NinebotDash 1.6.4.
- Delivered E:\codex_project\CarWithin\CarDash-1.3.1-build1101-unsigned.ipa (6545618 bytes) and adjacent verification JSON. SHA256: 5352c816ae3bc8ab89bcab66b2bcea0d6611ab25aa49f5e7613b21d976ab4ef0.
- Local checks verified the downloaded artifact digest, published IPA/report digests, iPhoneOS arm64 archive, Bundle ID/build and all identity relationships. Hardware verification is still pending.
- The separate newest-upstream update attempt 47328756286 failed at five changed source anchors in CarWithin 1.0.10 / NinebotDash 1.6.5; it did not publish or replace the working release. Latest-upstream adaptation remains separate from this baseline reconnect fix.
