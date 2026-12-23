#!/usr/bin/env bash
# MSDS Generator 在线版 Ubuntu 一键部署 / 升级脚本
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
COMPOSE_FILE="$ROOT_DIR/deploy/docker-compose.yml"
ENV_TEMPLATE="$ROOT_DIR/deploy/.env.example"
ENV_FILE="$ROOT_DIR/deploy/.env"
CERTS_DIR="$ROOT_DIR/deploy/certs"

PORT_ARG=""
BIND_ARG=""
ADMIN_USER_ARG=""
ADMIN_PASSWORD_ARG=""
TLS_CERT_ARG=""
TLS_KEY_ARG=""
DO_UPDATE=0
SKIP_DOCKER_INSTALL=0

die() { echo "错误：$*" >&2; exit 1; }
info() { echo "==> $*"; }
warn() { echo "警告：$*" >&2; }

usage() {
  cat <<'EOF'
用法：
  sudo bash deploy/ubuntu-deploy.sh [选项]

一键完成：安装 Docker（如未安装）、生成/保留 deploy/.env、构建镜像、启动服务、
等待容器健康检查、放行 UFW 端口并打印访问地址。

选项：
  --port PORT             对外 TCP 端口（默认 18443；不得使用服务器已占用端口）
  --bind ADDRESS          监听地址（默认 0.0.0.0；可设为 127.0.0.1 供反向代理使用）
  --user USER             首次创建的管理员用户名（默认 admin）
  --password PASSWORD     首次创建的管理员密码（至少 8 位；建议 16 位以上）
  --tls-cert FILE         可选：复制 TLS 证书（fullchain）并启用内置 HTTPS
  --tls-key FILE          可选：复制 TLS 私钥（必须与 --tls-cert 同时提供）
  --update                构建前执行 git pull --ff-only（仅 Git 仓库）
  --skip-docker-install   Docker 未安装时直接失败，不自动安装
  -h, --help              显示本帮助

注意：
  - 默认使用 18443/tcp，避让 22、80、443、16296、sing-box、Odoo、Avahi 等端口。
  - 首次生成的密码只显示一次，也保存在权限 600 的 deploy/.env 中；请在网页右上角修改密码。
  - 现有数据保存在 Docker 命名卷 msds_data，重新运行本脚本升级不会删除数据。
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --port) PORT_ARG="${2:-}"; shift 2 ;;
    --bind) BIND_ARG="${2:-}"; shift 2 ;;
    --user) ADMIN_USER_ARG="${2:-}"; shift 2 ;;
    --password) ADMIN_PASSWORD_ARG="${2:-}"; shift 2 ;;
    --tls-cert) TLS_CERT_ARG="${2:-}"; shift 2 ;;
    --tls-key) TLS_KEY_ARG="${2:-}"; shift 2 ;;
    --update) DO_UPDATE=1; shift ;;
    --skip-docker-install) SKIP_DOCKER_INSTALL=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; die "未知选项：$1" ;;
  esac
done

if [[ "${EUID:-$(id -u)}" -ne 0 ]]; then
  die "请使用 root 权限运行：sudo bash deploy/ubuntu-deploy.sh"
fi

[[ -f "$COMPOSE_FILE" ]] || die "找不到 $COMPOSE_FILE"
[[ -f "$ENV_TEMPLATE" ]] || die "找不到 $ENV_TEMPLATE"
[[ -f "$ROOT_DIR/web/app.py" ]] || die "当前目录不是 MSDS Generator 项目根目录"

port_is_blocked() {
  local port="$1"
  case "$port" in
    22|80|443|16296|5353|54059|60536|5432|8069|8072|9120|20241|20242|46845|10251|53)
      return 0 ;;
  esac
  if (( port >= 8881 && port <= 8893 )); then
    return 0
  fi
  return 1
}

need_python() {
  if ! command -v python3 >/dev/null 2>&1; then
    apt-get update
    apt-get install -y python3
  fi
}

env_get() {
  local key="$1"
  [[ -f "$ENV_FILE" ]] || return 0
  grep -E "^${key}=" "$ENV_FILE" | tail -n 1 | cut -d= -f2- | tr -d '\r' || true
}

env_set() {
  local key="$1" value="$2"
  need_python
  python3 - "$ENV_FILE" "$key" "$value" <<'PY'
import sys
from pathlib import Path
path, key, value = sys.argv[1:4]
p = Path(path)
lines = p.read_text(encoding="utf-8").splitlines() if p.exists() else []
prefix = key + "="
out, found = [], False
for line in lines:
    if line.startswith(prefix):
        out.append(prefix + value)
        found = True
    else:
        out.append(line)
if not found:
    out.append(prefix + value)
p.write_text("\n".join(out) + "\n", encoding="utf-8")
PY
}

install_docker() {
  [[ "$SKIP_DOCKER_INSTALL" == 1 ]] && die "Docker 未安装，且指定了 --skip-docker-install"
  [[ -r /etc/os-release ]] || die "无法识别系统版本（缺少 /etc/os-release）"
  # shellcheck disable=SC1091
  . /etc/os-release
  if [[ "${ID:-}" != "ubuntu" ]]; then
    warn "本脚本按 Ubuntu 编写，当前系统为 ${PRETTY_NAME:-unknown}，仍尝试使用 Docker Ubuntu 源"
  fi
  info "安装 Docker Engine 和 Docker Compose 插件（需要网络和 apt）"
  export DEBIAN_FRONTEND=noninteractive
  apt-get update
  apt-get install -y ca-certificates curl gnupg python3
  install -m 0755 -d /etc/apt/keyrings
  if [[ ! -s /etc/apt/keyrings/docker.asc ]]; then
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
    chmod a+r /etc/apt/keyrings/docker.asc
  fi
  local arch codename
  arch="$(dpkg --print-architecture)"
  codename="${VERSION_CODENAME:-jammy}"
  echo "deb [arch=${arch} signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${codename} stable" \
    > /etc/apt/sources.list.d/docker.list
  apt-get update
  apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
  systemctl enable --now docker
}

if [[ "$DO_UPDATE" == 1 ]]; then
  GIT_CMD=(git)
  if [[ -n "${SUDO_USER:-}" && "${SUDO_USER}" != "root" ]]; then
    GIT_CMD=(sudo -u "$SUDO_USER" git)
  fi
  if command -v git >/dev/null 2>&1 && "${GIT_CMD[@]}" -C "$ROOT_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    info "更新源码：git pull --ff-only"
    "${GIT_CMD[@]}" -C "$ROOT_DIR" pull --ff-only
  else
    warn "当前目录不是 Git 仓库，跳过 --update"
  fi
fi

if ! command -v docker >/dev/null 2>&1; then
  install_docker
fi
if ! docker info >/dev/null 2>&1; then
  info "启动 Docker 服务"
  systemctl enable --now docker || true
  sleep 2
fi
docker info >/dev/null 2>&1 || die "Docker daemon 未运行，请检查 systemctl status docker"
if ! docker compose version >/dev/null 2>&1; then
  install_docker
fi

NEW_ENV=0
if [[ ! -f "$ENV_FILE" ]]; then
  cp "$ENV_TEMPLATE" "$ENV_FILE"
  chmod 600 "$ENV_FILE"
  NEW_ENV=1
fi

CURRENT_PORT="$(env_get MSDS_HOST_PORT || true)"
PORT="${PORT_ARG:-${CURRENT_PORT:-18443}}"
[[ "$PORT" =~ ^[0-9]+$ ]] || die "端口必须是数字：$PORT"
(( PORT >= 1024 && PORT <= 65535 )) || die "为了安全，请使用 1024–65535 之间的非保留端口"
if port_is_blocked "$PORT"; then
  die "端口 $PORT 已被本脚本列入禁用列表（服务器已有服务/保留端口），请改用例如 18443。"
fi

CURRENT_BIND="$(env_get MSDS_BIND_ADDRESS || true)"
BIND="${BIND_ARG:-${CURRENT_BIND:-0.0.0.0}}"
[[ "$BIND" =~ ^[0-9.]+$ ]] || die "监听地址只支持 IPv4 地址，例如 0.0.0.0 或 127.0.0.1"
env_set MSDS_HOST_PORT "$PORT"
env_set MSDS_BIND_ADDRESS "$BIND"

CURRENT_USER="$(env_get MSDS_ADMIN_USER || true)"
ADMIN_USER="${ADMIN_USER_ARG:-${CURRENT_USER:-admin}}"
[[ -n "$ADMIN_USER" ]] || ADMIN_USER="admin"
env_set MSDS_ADMIN_USER "$ADMIN_USER"

GENERATED_PASSWORD=""
CURRENT_PASSWORD="$(env_get MSDS_ADMIN_PASSWORD || true)"
if [[ -n "$ADMIN_PASSWORD_ARG" ]]; then
  (( ${#ADMIN_PASSWORD_ARG} >= 8 )) || die "管理员密码至少 8 位，建议 16 位以上"
  env_set MSDS_ADMIN_PASSWORD "$ADMIN_PASSWORD_ARG"
elif [[ "$NEW_ENV" == 1 && -z "$CURRENT_PASSWORD" ]]; then
  need_python
  GENERATED_PASSWORD="$(python3 -c 'import secrets; print(secrets.token_hex(12))')"
  env_set MSDS_ADMIN_PASSWORD "$GENERATED_PASSWORD"
elif [[ -z "$CURRENT_PASSWORD" ]]; then
  warn "deploy/.env 中 MSDS_ADMIN_PASSWORD 为空；首次启动的临时密码请查看 docker compose logs msds-web"
fi

if [[ -n "$TLS_CERT_ARG" || -n "$TLS_KEY_ARG" ]]; then
  [[ -n "$TLS_CERT_ARG" && -n "$TLS_KEY_ARG" ]] || die "--tls-cert 和 --tls-key 必须同时提供"
  [[ -f "$TLS_CERT_ARG" ]] || die "找不到 TLS 证书：$TLS_CERT_ARG"
  [[ -f "$TLS_KEY_ARG" ]] || die "找不到 TLS 私钥：$TLS_KEY_ARG"
  mkdir -p "$CERTS_DIR"
  cp "$TLS_CERT_ARG" "$CERTS_DIR/fullchain.pem"
  cp "$TLS_KEY_ARG" "$CERTS_DIR/privkey.pem"
  chmod 644 "$CERTS_DIR/fullchain.pem"
  chown 1000:1000 "$CERTS_DIR/privkey.pem" 2>/dev/null || true
  chmod 600 "$CERTS_DIR/privkey.pem"
  env_set MSDS_SSL_CERTFILE "/certs/fullchain.pem"
  env_set MSDS_SSL_KEYFILE "/certs/privkey.pem"
  env_set MSDS_COOKIE_SECURE "1"
fi
chmod 600 "$ENV_FILE"

# 端口冲突检查：如果占用者就是本项目的 msds-web（重复部署/升级），允许继续。
if command -v ss >/dev/null 2>&1; then
  LISTENERS="$(ss -ltnH 2>/dev/null || true)"
  if printf '%s\n' "$LISTENERS" | awk '{print $4}' | grep -Eq "[:.]${PORT}$"; then
    if docker ps --format '{{.Names}}' | grep -qx 'msds-web' \
      && docker port msds-web 18443/tcp 2>/dev/null | grep -Eq "[:.]${PORT}$"; then
      info "检测到 msds-web 已在运行，按升级方式重新构建并重启"
    else
      die "端口 ${PORT} 已被其他服务监听，请换端口：ss -ltnp | grep ':${PORT}'"
    fi
  fi
else
  warn "系统没有 ss 命令，跳过端口占用检查"
fi

if [[ "$BIND" == "0.0.0.0" ]] && command -v ufw >/dev/null 2>&1; then
  if ufw status 2>/dev/null | grep -q "Status: active"; then
    info "UFW 已启用，放行 ${PORT}/tcp"
    ufw allow "${PORT}/tcp" >/dev/null
  fi
fi

info "校验 Docker Compose 配置"
docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" config -q

if [[ "$(env_get MSDS_SESSION_ENABLED || true)" != "0" ]]; then
  info "构建原版 PySide6 桌面会话镜像（首次构建体积较大，可能需要 10–20 分钟）"
  SESSION_IMAGE="$(env_get MSDS_SESSION_IMAGE || true)"
  SESSION_IMAGE="${SESSION_IMAGE:-msds-session:latest}"
  docker build -f "$ROOT_DIR/deploy/session/Dockerfile" -t "$SESSION_IMAGE" "$ROOT_DIR"
fi

info "构建在线版镜像并启动服务（首次构建可能需要几分钟）"
docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" up -d --build --remove-orphans

info "等待容器健康检查"
HEALTH_OK=0
for _ in $(seq 1 60); do
  if docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" exec -T msds-web python -m web.healthcheck >/dev/null 2>&1; then
    HEALTH_OK=1
    break
  fi
  sleep 2
done
if [[ "$HEALTH_OK" != 1 ]]; then
  echo "---- msds-web 最近日志 ----" >&2
  docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" logs --tail=120 msds-web >&2 || true
  die "msds-web 健康检查未通过"
fi

SCHEME="http"
if [[ -n "$(env_get MSDS_SSL_CERTFILE || true)" ]]; then
  SCHEME="https"
fi
CURL_OPTS=(-fsS --max-time 4)
if [[ "$SCHEME" == "https" ]]; then
  CURL_OPTS+=(-k)
fi
HOST_URL="${SCHEME}://127.0.0.1:${PORT}/healthz"
if curl "${CURL_OPTS[@]}" "$HOST_URL" >/dev/null 2>&1; then
  info "宿主机健康检查通过：$HOST_URL"
else
  warn "容器内部健康检查通过，但宿主机访问 $HOST_URL 失败；请检查监听地址 ${BIND} 和防火墙"
fi

LOCAL_IP="$(hostname -I 2>/dev/null | awk '{print $1}' || true)"
echo
echo "============================================================"
echo " MSDS Generator 在线版已启动"
echo "============================================================"
echo "访问地址：${SCHEME}://<服务器IP>:${PORT}/"
if [[ -n "$LOCAL_IP" ]]; then
  echo "本机地址：${SCHEME}://${LOCAL_IP}:${PORT}/"
fi
echo "管理员：${ADMIN_USER}"
if [[ -n "$GENERATED_PASSWORD" ]]; then
  echo "首次登录临时密码：${GENERATED_PASSWORD}"
  echo "请登录后点击右上角「修改密码」立即修改；密码也已写入 deploy/.env（权限 600）。"
elif [[ -z "$CURRENT_PASSWORD" && -z "$ADMIN_PASSWORD_ARG" ]]; then
  echo "管理员密码：请查看 docker compose -f deploy/docker-compose.yml --env-file deploy/.env logs msds-web | grep 临时密码"
elif [[ -n "$ADMIN_PASSWORD_ARG" ]]; then
  echo "管理员密码：已按 --password 设置（不在此重复显示）"
else
  echo "管理员密码：沿用 deploy/.env 中已有密码"
fi
echo "服务名：msds-web；数据卷：msds_data（升级不会删除）"
echo "如果无法从公网访问，请在云厂商安全组放行 TCP ${PORT}（不要改动现有 22/80/443 规则）。"
echo "查看日志：docker compose -f deploy/docker-compose.yml --env-file deploy/.env logs -f msds-web"
echo "============================================================"
