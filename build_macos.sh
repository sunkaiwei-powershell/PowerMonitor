#!/usr/bin/env bash
# Build a macOS .app and .dmg for Power Monitor.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "This script must be run on macOS." >&2
  exit 1
fi

APP="PowerMonitor"
PYTHON_BIN="${PYTHON_BIN:-python3}"
VERSION="$("$PYTHON_BIN" -c 'import power_monitor; print(power_monitor.__version__)')"
BUILD_DIR="${BUILD_DIR:-$ROOT/build/macos}"
VENV="$BUILD_DIR/venv"
ICONSET="$BUILD_DIR/icon.iconset"
ICNS="$BUILD_DIR/icon.icns"

rm -rf "$BUILD_DIR"
mkdir -p "$BUILD_DIR" "$ICONSET"
"$PYTHON_BIN" -m venv "$VENV"
"$VENV/bin/python" -m pip install --upgrade pip
"$VENV/bin/pip" install -r requirements-macos.txt pyinstaller

for size in 16 32 128 256 512; do
  sips -z "$size" "$size" assets/icon.png \
    --out "$ICONSET/icon_${size}x${size}.png" >/dev/null
  sips -z "$((size * 2))" "$((size * 2))" assets/icon.png \
    --out "$ICONSET/icon_${size}x${size}@2x.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o "$ICNS"

"$VENV/bin/python" -m PyInstaller \
  --noconfirm --clean --windowed \
  --name "$APP" \
  --icon "$ICNS" \
  --add-data "$ROOT/assets:assets" \
  --collect-all pyqtgraph \
  --hidden-import pynvml \
  --osx-bundle-identifier com.sunkaiwei.powermonitor \
  --distpath "$BUILD_DIR/dist" \
  --workpath "$BUILD_DIR/pyinstaller" \
  --specpath "$BUILD_DIR" \
  "$ROOT/power_monitor.py"

mkdir -p "$ROOT/dist"
if command -v hdiutil >/dev/null 2>&1; then
  hdiutil create \
    -volname "Power Monitor" \
    -srcfolder "$BUILD_DIR/dist/$APP.app" \
    -ov -format UDZO \
    "$ROOT/dist/${APP}_${VERSION}_macOS.dmg"
  echo "Built: $ROOT/dist/${APP}_${VERSION}_macOS.dmg"
else
  ditto -c -k --sequesterRsrc --keepParent \
    "$BUILD_DIR/dist/$APP.app" \
    "$ROOT/dist/${APP}_${VERSION}_macOS.zip"
  echo "Built: $ROOT/dist/${APP}_${VERSION}_macOS.zip"
fi
