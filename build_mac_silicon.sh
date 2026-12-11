#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
WORKSPACE_DIR="$(cd "$PROJECT_DIR/.." && pwd)"
VERSION="$(tr -d '\n' < "$PROJECT_DIR/VERSION")"
VERSION_UNDERSCORE="${VERSION//./_}"
APP_NAME="Local File Renamer V${VERSION_UNDERSCORE}"
ZIP_NAME="Local_File_Renamer_v${VERSION_UNDERSCORE}_macOS_Apple_Silicon.zip"

LOCAL_PYINSTALLER="$WORKSPACE_DIR/s3_copy_desktop_app/.venv/bin/pyinstaller"
if [[ -x "$LOCAL_PYINSTALLER" ]]; then
  PYINSTALLER_BIN="$LOCAL_PYINSTALLER"
elif command -v pyinstaller >/dev/null 2>&1; then
  PYINSTALLER_BIN="$(command -v pyinstaller)"
else
  echo "PyInstaller not found. Install it with: pip install pyinstaller"
  exit 1
fi

cd "$PROJECT_DIR"

PYTHON_BIN="${PYTHON_BIN:-$(dirname "$PYINSTALLER_BIN")/python}"
"$PYTHON_BIN" -m PyInstaller --noconfirm --clean "$PROJECT_DIR/local_file_renamer_mac.spec"
APP_PATH="$PROJECT_DIR/dist/$APP_NAME.app"
"$PYTHON_BIN" release_metadata.py sidecar "$APP_PATH/Contents/Resources"
codesign --force --deep --sign - "$APP_PATH"
codesign --verify --deep --strict "$APP_PATH"
"$PYTHON_BIN" release_metadata.py verify-mac "$APP_PATH"
"$APP_PATH/Contents/MacOS/$APP_NAME" --self-test "$PROJECT_DIR/build/package-check-macOS.json"

mkdir -p "$PROJECT_DIR/downloads"
find "$PROJECT_DIR/dist/$APP_NAME.app" -name '._*' -type f -delete
COPYFILE_DISABLE=1 ditto -c -k --norsrc --noextattr --keepParent "$PROJECT_DIR/dist/$APP_NAME.app" "$PROJECT_DIR/downloads/$ZIP_NAME"
(cd "$PROJECT_DIR/downloads" && shasum -a 256 "$ZIP_NAME" > SHA256SUMS-macOS.txt)
"$PYTHON_BIN" release_metadata.py mac-report "$APP_PATH" --artifact "$PROJECT_DIR/downloads/$ZIP_NAME" --report "$PROJECT_DIR/downloads/Package_Metadata_macOS.json"

echo "Build complete: $PROJECT_DIR/dist/$APP_NAME.app"
echo "Package complete: $PROJECT_DIR/downloads/$ZIP_NAME"
echo "Architecture: $(uname -m)"
