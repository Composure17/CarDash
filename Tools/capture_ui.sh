#!/bin/bash
# Actual simulator captures, not generated mockups. Modified 2026-12-02.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
mkdir -p build/screenshots
exec > >(tee build/screenshots/capture.log) 2>&1
python3 Tools/prepare_fusion.py
export TDS_BUNDLE_IDENTIFIER=local.lok.ridescreen.fusion
python3 build/Fusion/Tools/generate_project.py
xcodebuild -project build/Fusion/TDSCarKit.xcodeproj -scheme TDSCarKit \
  -configuration Release -sdk iphonesimulator -destination 'generic/platform=iOS Simulator' \
  -derivedDataPath "$root/build/SimulatorData" -jobs 2 \
  CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO CODE_SIGN_IDENTITY="" \
  CODE_SIGN_ENTITLEMENTS="" DEVELOPMENT_TEAM="" build
xcrun simctl list runtimes -j > build/screenshots/runtimes.json
runtime="$(python3 - <<'PY'
import json
runtimes = json.load(open('build/screenshots/runtimes.json'))['runtimes']
available = [r for r in runtimes if r.get('isAvailable') and '.iOS-' in r['identifier']]
if not available:
    raise SystemExit('No installed iOS Simulator runtime is available')
available.sort(key=lambda r: tuple(map(int, r['version'].split('.'))))
print(available[-1]['identifier'])
PY
)"
device="$(xcrun simctl create CarDashScreens com.apple.CoreSimulator.SimDeviceType.iPhone-16-Pro "$runtime")"
trap 'xcrun simctl shutdown "$device" >/dev/null 2>&1 || true' EXIT
xcrun simctl boot "$device"
xcrun simctl bootstatus "$device" -b
xcrun simctl status_bar "$device" override --time 9:41 --dataNetwork wifi --wifiMode active --wifiBars 3 --batteryState charged --batteryLevel 100
xcrun simctl ui "$device" appearance light
xcrun simctl install "$device" "$root/build/SimulatorData/Build/Products/Release-iphonesimulator/TDSCarKit.app"
xcrun simctl privacy "$device" grant all "$TDS_BUNDLE_IDENTIFIER" || true
for tab in carplay themes themes-light vehicle; do
  mode="$tab"
  appearance=dark
  if [ "$tab" = themes-light ]; then mode=themes; appearance=light; fi
  xcrun simctl terminate "$device" "$TDS_BUNDLE_IDENTIFIER" >/dev/null 2>&1 || true
  SIMCTL_CHILD_CARDASH_SCREENSHOT_TAB="$mode" xcrun simctl launch "$device" "$TDS_BUNDLE_IDENTIFIER" -AppleLanguages '(zh-Hans)' -AppleLocale zh_CN -nd_has_seen_welcome_guide_v1 YES -nd_panel_appearance "$appearance"
  sleep 8
  xcrun simctl io "$device" screenshot "$root/build/screenshots/CarDash-$tab.png"
done
python3 - <<'PY'
import json, os
from pathlib import Path
files = ['CarDash-carplay.png', 'CarDash-themes.png', 'CarDash-themes-light.png', 'CarDash-vehicle.png']
assert all((Path('build/screenshots') / file).is_file() for file in files)
Path('build/screenshots/capture-info.json').write_text(json.dumps({
    'source_revision': os.environ.get('GITHUB_SHA'),
    'capture': 'iPhone 16 Pro iOS Simulator, actual app UI',
    'connected_to_vehicle': False,
    'files': files
}, indent=2))
PY
