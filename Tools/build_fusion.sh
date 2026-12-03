#!/bin/bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
mkdir -p build/logs build/artifacts
python3 Tools/prepare_fusion.py
export TDS_BUNDLE_IDENTIFIER=local.lok.ridescreen.fusion
cd build/Fusion
python3 Tools/generate_project.py
swift test -c release --jobs 2 --disable-sandbox 2>&1 | tee "$root/build/logs/carwithin-tests.txt"
bash Tools/test_ninebot43.sh 2>&1 | tee "$root/build/logs/ninebot43-tests.txt"
bash Tools/test_kove450rr_media.sh 2>&1 | tee "$root/build/logs/carplay-media-tests.txt"
bash Tools/test_kove450rr_source.sh 2>&1 | tee "$root/build/logs/carplay-source-tests.txt"
swift test -c release --jobs 2 --disable-sandbox --package-path Vendor/NinebotDash 2>&1 | tee "$root/build/logs/dashboard-tests.txt"
xcodebuild -project TDSCarKit.xcodeproj -scheme TDSCarKit \
  -configuration Release -sdk iphoneos -destination 'generic/platform=iOS' \
  -derivedDataPath "$root/build/DerivedData" -jobs 2 \
  CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO CODE_SIGN_IDENTITY="" \
  CODE_SIGN_ENTITLEMENTS="" DEVELOPMENT_TEAM="" build \
  2>&1 | tee "$root/build/logs/ios-build.txt"
python3 "$root/Tools/package_unsigned_ipa.py" \
  --app "$root/build/DerivedData/Build/Products/Release-iphoneos/TDSCarKit.app" \
  --output "$root/build/artifacts/CarDash-build-only.ipa" \
  --report "$root/build/artifacts/build-info.json"
