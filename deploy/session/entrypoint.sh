#!/usr/bin/env bash
# 每用户独立 PySide6 桌面会话：Xvfb + openbox + x11vnc + noVNC(websockify)
set -Eeuo pipefail

APP_SRC=/app
WORKSPACE=/data/workspace
export HOME=/data/home
export XDG_CONFIG_HOME=/data/home/.config
export XDG_CACHE_HOME=/data/home/.cache
export DISPLAY=:99
export QT_QPA_PLATFORM=xcb
export QT_STYLE_OVERRIDE=Fusion
export PYTHONPATH="$WORKSPACE"
export LANG=C.UTF-8

mkdir -p "$WORKSPACE" "$HOME" "$XDG_CONFIG_HOME" "$XDG_CACHE_HOME" /tmp/msds-session

# 首次启动：每个用户拥有独立工作目录（含可写配置/数据库/缓存），不共享业务文件。
if [[ ! -f "$WORKSPACE/run_msds_pyside6.py" ]]; then
  cp -a "$APP_SRC/." "$WORKSPACE/"
else
  # 每次启动同步代码和只读资源到用户工作区，保留 chemical_database 中用户业务数据。
  for d in src gui_pyside6 web assets fonts pictograms hpstatements ghs_templates config; do
    if [[ -d "$APP_SRC/$d" ]]; then
      rm -rf "$WORKSPACE/${d}.new"
      cp -a "$APP_SRC/$d" "$WORKSPACE/${d}.new"
      rm -rf "$WORKSPACE/$d"
      mv "$WORKSPACE/${d}.new" "$WORKSPACE/$d"
    fi
  done
  cp -a "$APP_SRC/run_msds_pyside6.py" "$WORKSPACE/run_msds_pyside6.py"
  mkdir -p "$WORKSPACE/chemical_database"
  # 缺失的参考数据补齐；不覆盖用户已有的配置文件/业务数据库。
  cp -an "$APP_SRC/chemical_database/." "$WORKSPACE/chemical_database/" 2>/dev/null || true
fi

cd "$WORKSPACE"
mkdir -p "$WORKSPACE/user_files" "$WORKSPACE/exports"
printf '%s\n' \
  '文件传输目录说明：' \
  '  浏览器上传的文件位于当前工作目录的 user_files/ 子目录；' \
  '  请将需要下载到浏览器的导出文件保存到 exports/ 子目录。' \
  '  桌面程序文件对话框请使用以上路径，浏览器工作区“文件上传/下载”页面可查看。' \
  > "$WORKSPACE/文件传输目录说明.txt"

Xvfb :99 -screen 0 1440x900x24 -nolisten tcp +extension GLX +render -noreset \
  > /tmp/msds-session/xvfb.log 2>&1 &
XVFB_PID=$!

for _ in $(seq 1 60); do
  if xdpyinfo -display :99 >/dev/null 2>&1; then
    break
  fi
  sleep 0.5
done

openbox --sm-disable > /tmp/msds-session/openbox.log 2>&1 &
OPENBOX_PID=$!

x11vnc -display :99 -forever -shared -nopw -localhost -rfbport 5900 \
  -wait 30 -defer 20 > /tmp/msds-session/x11vnc.log 2>&1 &
X11VNC_PID=$!

websockify --web /usr/share/novnc 6080 127.0.0.1:5900 \
  > /tmp/msds-session/websockify.log 2>&1 &
WS_PID=$!

cleanup() {
  kill "$WS_PID" "$X11VNC_PID" "$OPENBOX_PID" "$XVFB_PID" 2>/dev/null || true
}
trap cleanup EXIT

# 启动与 Windows 版相同的 PySide6 主界面。退出即结束本用户会话，数据留在 /data。
echo "[msds-session] starting original PySide6 UI in $WORKSPACE"
python3 run_msds_pyside6.py
