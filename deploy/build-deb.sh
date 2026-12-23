#!/usr/bin/env bash
# 在 Ubuntu 上构建 msds-server 安装包（不依赖预装 Python 环境，运行时由一键脚本构建容器镜像）
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="${VERSION:-1.0.0}"
ARCH="all"
OUT="$ROOT/packaging/output"
BUILD="$ROOT/packaging/deb/build/msds-server_${VERSION}_${ARCH}"
command -v dpkg-deb >/dev/null || { echo "需要 dpkg-deb（请在 Ubuntu/Debian 上运行）" >&2; exit 1; }
rm -rf "$BUILD"
mkdir -p "$BUILD/DEBIAN" "$BUILD/opt/msds" "$BUILD/usr/local/bin" "$BUILD/lib/systemd/system"

# 复制源码和在线版运行文件；排除开发产物/密钥/用户数据
tar -C "$ROOT" \
  --exclude='./.git' --exclude='./build' --exclude='./dist' --exclude='./node_modules' \
  --exclude='./web_data' --exclude='./backups' --exclude='./deploy/.env' \
  --exclude='./deploy/certs' --exclude='./packaging/deb/build' --exclude='./packaging/output' \
  --exclude='./__pycache__' --exclude='*.pyc' -cf - . | tar -C "$BUILD/opt/msds" -xf -

install -m 0755 "$ROOT/deploy/deb/msds-server" "$BUILD/usr/local/bin/msds-server"
install -m 0644 "$ROOT/deploy/deb/msds-server.service" "$BUILD/lib/systemd/system/msds-server.service"
install -m 0755 "$ROOT/deploy/deb/postinst" "$BUILD/DEBIAN/postinst"
install -m 0755 "$ROOT/deploy/deb/prerm" "$BUILD/DEBIAN/prerm"
sed "s/@VERSION@/$VERSION/g" "$ROOT/deploy/deb/control.in" > "$BUILD/DEBIAN/control"
SIZE="$(du -sk "$BUILD/opt/msds" "$BUILD/usr/local/bin" "$BUILD/lib/systemd/system" | awk '{s+=$1} END {print s}')"
echo "Installed-Size: $SIZE" >> "$BUILD/DEBIAN/control"
find "$BUILD" -type d -exec chmod 0755 {} +
mkdir -p "$OUT"
dpkg-deb --build "$BUILD" "$OUT/msds-server_${VERSION}_${ARCH}.deb"
echo "已生成：$OUT/msds-server_${VERSION}_${ARCH}.deb"
