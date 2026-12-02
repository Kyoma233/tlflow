#!/usr/bin/env bash
# 构建 macOS 安装包：延时出片.app + .dmg
#
#   bash macos/build_dmg.sh
#
# 构建机需要（只有构建时用得上，产物自带 Python，用户机器上不需要）：
#   brew install python@3.13 python-tk@3.13
#
# 产物：
#   dist/延时出片.app
#   dist/tlflow-<版本>-macos-<arch>.dmg
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

VERSION="${VERSION:-0.1.0}"
ARCH="$(uname -m)"
PYTHON="${PYTHON:-/opt/homebrew/opt/python@3.13/bin/python3.13}"
APP_NAME="延时出片"
VENV="$ROOT/build/venv"

echo "==> 检查构建用 Python（需要 tkinter / Tk 8.6+）"
if [ ! -x "$PYTHON" ]; then
  echo "找不到 $PYTHON" >&2
  echo "先装：brew install python@3.13 python-tk@3.13" >&2
  exit 1
fi
"$PYTHON" - <<'PY'
import sys, tkinter
if tkinter.TkVersion < 8.6:
    sys.exit("Tk %s 太旧，出不了窗口（macOS 上要 8.6+）：brew install python-tk@3.13"
             % tkinter.TkVersion)
print("    Python %s，Tk %s" % (sys.version.split()[0], tkinter.TkVersion))
PY

echo "==> 准备构建环境（venv 在 build/venv）"
if [ ! -x "$VENV/bin/pyinstaller" ]; then
  "$PYTHON" -m venv "$VENV"
  "$VENV/bin/pip" -q install --upgrade pip
  "$VENV/bin/pip" -q install numpy Pillow pyinstaller
fi

echo "==> 生成应用图标"
ICNS="$ROOT/macos/tlflow.icns"
if [ ! -f "$ICNS" ]; then
  SRC_IMG="$ROOT/docs/images/hero.jpg"
  ICONSET="$ROOT/build/tlflow.iconset"
  rm -rf "$ICONSET"; mkdir -p "$ICONSET"
  # 居中裁成正方形再缩到各个尺寸（hero.jpg 是 1600x1200）
  TMP="$ROOT/build/icon_base.png"
  sips -s format png --cropToHeightWidth 1200 1200 "$SRC_IMG" --out "$TMP" >/dev/null
  for SZ in 16 32 128 256 512; do
    sips -z $SZ $SZ        "$TMP" --out "$ICONSET/icon_${SZ}x${SZ}.png"     >/dev/null
    sips -z $((SZ*2)) $((SZ*2)) "$TMP" --out "$ICONSET/icon_${SZ}x${SZ}@2x.png" >/dev/null
  done
  iconutil -c icns "$ICONSET" -o "$ICNS"
fi

echo "==> 跑单元测试"
"$VENV/bin/pip" -q install pytest 2>/dev/null || true
PYTHONPATH=src "$VENV/bin/python" -m pytest tests/ -q

echo "==> PyInstaller 打包"
rm -rf "$ROOT/build/pyi" "$ROOT/dist/$APP_NAME.app"
"$VENV/bin/pyinstaller" --noconfirm --clean \
  --distpath "$ROOT/dist" --workpath "$ROOT/build/pyi" \
  "$ROOT/macos/tlflow.spec" >"$ROOT/build/pyinstaller.log" 2>&1 || {
    tail -30 "$ROOT/build/pyinstaller.log" >&2
    exit 1
  }

echo "==> adhoc 签名"
codesign --force --deep --sign - \
  --options runtime \
  --entitlements "$ROOT/macos/entitlements.plist" \
  "$ROOT/dist/$APP_NAME.app"
codesign --verify --verbose=2 "$ROOT/dist/$APP_NAME.app" 2>&1 | tail -3

echo "==> 组装 dmg"
STAGE="$ROOT/build/dmg"
rm -rf "$STAGE"; mkdir -p "$STAGE"
cp -R "$ROOT/dist/$APP_NAME.app" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
cp "$ROOT/macos/安装说明.txt" "$STAGE/安装说明.txt"
# 去掉扩展属性，免得 dmg 里带一堆 com.apple.quarantine 之外的杂项
xattr -cr "$STAGE/$APP_NAME.app" || true

DMG="$ROOT/dist/tlflow-${VERSION}-macos-${ARCH}.dmg"
rm -f "$DMG"
hdiutil create -quiet -volname "$APP_NAME" -srcfolder "$STAGE" \
  -fs HFS+ -format UDZO -ov "$DMG"

echo
echo "完成："
du -sh "$ROOT/dist/$APP_NAME.app" "$DMG" | sed 's/^/    /'
echo "    $DMG"
