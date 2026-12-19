#!/usr/bin/env bash
# Build a Debian package for Power Monitor on Debian/Ubuntu (including WSL).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

APP="power-monitor"
PYTHON_BIN="${PYTHON_BIN:-python3}"
VERSION="$("$PYTHON_BIN" -c 'import power_monitor; print(power_monitor.__version__)')"
ARCH="$(dpkg --print-architecture)"
BUILD_DIR="${BUILD_DIR:-$ROOT/build/deb}"
VENV="$BUILD_DIR/venv"
PKG="$BUILD_DIR/pkg/${APP}_${VERSION}_${ARCH}"

command -v dpkg-deb >/dev/null 2>&1 || {
  echo "dpkg-deb not found. Install dpkg-dev first." >&2
  exit 1
}

rm -rf "$BUILD_DIR"
mkdir -p "$BUILD_DIR"
"$PYTHON_BIN" -m venv "$VENV"
"$VENV/bin/python" -m pip install --upgrade pip
"$VENV/bin/pip" install -r requirements-linux.txt pyinstaller

"$VENV/bin/python" -m PyInstaller \
  --noconfirm --clean --onefile --windowed \
  --name "$APP" \
  --add-data "$ROOT/assets:assets" \
  --collect-all pyqtgraph \
  --hidden-import pynvml \
  --distpath "$BUILD_DIR/dist" \
  --workpath "$BUILD_DIR/pyinstaller" \
  --specpath "$BUILD_DIR" \
  "$ROOT/power_monitor.py"

mkdir -p \
  "$PKG/DEBIAN" \
  "$PKG/usr/bin" \
  "$PKG/usr/share/applications" \
  "$PKG/usr/share/icons/hicolor/256x256/apps" \
  "$PKG/usr/share/doc/$APP"

install -m 0755 "$BUILD_DIR/dist/$APP" "$PKG/usr/bin/$APP"
install -m 0644 assets/icon.png \
  "$PKG/usr/share/icons/hicolor/256x256/apps/$APP.png"
install -m 0644 packaging/power-monitor.desktop \
  "$PKG/usr/share/applications/$APP.desktop"
cp README.md PACKAGING.md "$PKG/usr/share/doc/$APP/" 2>/dev/null || true

cat > "$PKG/DEBIAN/control" <<EOF
Package: $APP
Version: $VERSION
Section: utils
Priority: optional
Architecture: $ARCH
Maintainer: sunkaiwei-powershell <2409172545@qq.com>
Depends: libc6, libgl1, libegl1, libxkbcommon-x11-0, libdbus-1-3, libxcb-cursor0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1, libxcb-render-util0, libxcb-shape0, libxcb-xinerama0, libxcb-xkb1, libxkbcommon0, libfontconfig1
Description: Real-time power and battery monitor for laptops
 Power Monitor displays CPU/GPU/memory/storage/battery power data.
 Windows has the full sensor backend; Linux/macOS use a limited backend.
EOF

mkdir -p "$ROOT/dist"
dpkg-deb --build --root-owner-group "$PKG" \
  "$ROOT/dist/${APP}_${VERSION}_${ARCH}.deb"

echo "Built: $ROOT/dist/${APP}_${VERSION}_${ARCH}.deb"
