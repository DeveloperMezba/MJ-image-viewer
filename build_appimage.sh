#!/usr/bin/env bash
# Builds MJ-Image-Viewer-<version>-<arch>.AppImage from mj_viewer_app.py
# Run on a Linux machine with internet access (ideally Ubuntu 22.04 or older,
# so the AppImage works on as many distros as possible).
#
# Needs: python3 (with venv), wget or curl.
# Optional but recommended:  sudo apt install libxcb-cursor0
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

SRC="mj_viewer_app.py"
NAME="MJ-Image-Viewer"
BIN="mj-viewer"
VERSION="$(grep -m1 -oP "^VERSION\s*=\s*'\K[^']+" "$SRC" || echo 1.0.0)"
ARCH="$(uname -m)"
WORK="build"
APPDIR="$WORK/AppDir"

rm -rf "$WORK" dist
mkdir -p "$WORK"

echo "==> Creating virtualenv and installing dependencies"
python3 -m venv "$WORK/venv"
# shellcheck disable=SC1091
source "$WORK/venv/bin/activate"
pip install --quiet --upgrade pip
pip install --quiet pyqt6 pillow cryptography pyinstaller

echo "==> Generating icon"
python - <<'PY'
from PIL import Image, ImageDraw, ImageFont
S = 256
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle((12, 12, S - 12, S - 12), radius=56, fill="#1f9d4d")
font = None
for f in ("DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf", "NotoSans-Bold.ttf"):
    try:
        font = ImageFont.truetype(f, 112); break
    except OSError:
        pass
font = font or ImageFont.load_default()
d.text((S / 2, S / 2), "MJ", fill="white", font=font, anchor="mm")
img.save("build/mj-viewer.png")
PY

echo "==> Freezing with PyInstaller"
pyinstaller --noconfirm --clean --onedir --windowed \
  --name "$BIN" \
  --distpath "$WORK/dist" --workpath "$WORK/pyi" --specpath "$WORK" \
  --exclude-module tkinter \
  --exclude-module PyQt6.QtWebEngineCore --exclude-module PyQt6.QtWebEngineWidgets \
  --exclude-module PyQt6.QtQml --exclude-module PyQt6.QtQuick \
  "$SRC"

echo "==> Assembling AppDir"
mkdir -p "$APPDIR/usr/lib" "$APPDIR/usr/share/applications" \
         "$APPDIR/usr/share/icons/hicolor/256x256/apps"
cp -r "$WORK/dist/$BIN" "$APPDIR/usr/lib/$BIN"

# Qt >= 6.5's xcb plugin needs libxcb-cursor, which the PyQt6 wheels don't ship.
if ! find "$APPDIR/usr/lib/$BIN" -name 'libxcb-cursor.so*' | grep -q .; then
  CUR="$(ldconfig -p 2>/dev/null | awk '/libxcb-cursor\.so\.0/ {print $NF; exit}')"
  if [ -n "${CUR:-}" ]; then
    cp -L "$CUR" "$APPDIR/usr/lib/$BIN/_internal/"
  else
    echo "WARNING: libxcb-cursor0 not found on the build machine; the AppImage will"
    echo "         need it installed on the target system (sudo apt install libxcb-cursor0)."
  fi
fi

cp build/mj-viewer.png "$APPDIR/$BIN.png"
cp build/mj-viewer.png "$APPDIR/.DirIcon"
cp build/mj-viewer.png "$APPDIR/usr/share/icons/hicolor/256x256/apps/$BIN.png"

cat > "$APPDIR/$BIN.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=MJ Image Viewer
Comment=View, edit and convert MJ and common image formats
Exec=$BIN %F
Icon=$BIN
Terminal=false
Categories=Graphics;Viewer;
MimeType=image/png;image/jpeg;image/webp;image/bmp;image/gif;
StartupWMClass=$BIN
DESK
cp "$APPDIR/$BIN.desktop" "$APPDIR/usr/share/applications/"

cat > "$APPDIR/AppRun" <<'RUN'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
export LD_LIBRARY_PATH="$HERE/usr/lib/mj-viewer/_internal:${LD_LIBRARY_PATH:-}"
exec "$HERE/usr/lib/mj-viewer/mj-viewer" "$@"
RUN
chmod +x "$APPDIR/AppRun"

echo "==> Getting appimagetool"
TOOL="$WORK/appimagetool"
URL="https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-$ARCH.AppImage"
if command -v wget >/dev/null; then wget -q -O "$TOOL" "$URL"; else curl -fsSL -o "$TOOL" "$URL"; fi
chmod +x "$TOOL"

echo "==> Building AppImage"
OUT="$NAME-$VERSION-$ARCH.AppImage"
ARCH="$ARCH" "$TOOL" --appimage-extract-and-run "$APPDIR" "$OUT"

echo
echo "Done: $(pwd)/$OUT"
