# MSDS Generator 在线版 Ubuntu VPS 部署教程

本文面向 Ubuntu 22.04/24.04 LTS。目标是在一台已有 Odoo、Nginx、sing-box、cloudflared 等服务的 VPS 上，新增一个互不冲突的 MSDS Generator 在线版。

## 1. 部署后的结构

```text
浏览器 ── HTTPS（可选）或 HTTP ──> <服务器IP>:18443
                                      │
                                      ▼
                          Docker 容器 msds-web
                          ├─ FastAPI / Uvicorn
                          ├─ 自动检索、统一评估、16 部分生成
                          ├─ Word / PDF 导出
                          └─ SQLite + 文件（/data）
                                      │
                                      ▼
                          Docker 命名卷 msds_data
```

在线版不会启动 PostgreSQL、Redis 或后台 Worker，也不会占用 5432、6379 等端口。第一阶段使用容器内 `/data/msds_web.sqlite3`，适合单机、中小规模团队。

## 1.1 原版 PySide6 桌面工作区（浏览器远程显示）

当前分支新增了“原版界面”模式：登录后进入 `/workspace`，网关为该用户启动独立的 Linux 桌面会话容器，容器内运行与 Windows 安装版相同的 `run_msds_pyside6.py`、`gui_pyside6/` 和 `src/`，浏览器通过 noVNC 显示。每个用户拥有独立 Docker 卷 `msds_user_<用户ID>` 和独立 `chemical_database` 工作目录，互不覆盖。

首次部署需额外构建体积较大的会话镜像：

```bash
docker build -f deploy/session/Dockerfile -t msds-session:latest .
```

一键脚本 `ubuntu-deploy.sh` 会在 `MSDS_SESSION_ENABLED=1` 时自动构建该镜像。会话容器包含 Xvfb、Openbox、x11vnc、noVNC、PySide6、LibreOffice、Ghostscript 和中文字体；镜像首次构建和首次拉取依赖可能需要较长时间。

安全说明：

- 会话容器不会挂载 Docker Socket，只通过内部网络 `msds_net:6080` 提供 noVNC，浏览器只能通过 18443 登录网关访问；
- 网关容器需要挂载 `/var/run/docker.sock` 来启动会话，生产环境建议换成只允许容器生命周期操作的受限 Docker Socket Proxy；
- 当前每用户一个会话容器，建议根据 VPS 内存设置 `MSDS_SESSION_MEMORY` 和并发使用人数；默认单会话内存上限 1 GB；
- 浏览器远程显示对中文输入法、剪贴板、文件上传下载和打印需要通过实际浏览器测试，这些项目在 Linux 兼容性验收中逐项确认。

关闭会话：在工作区页面点击“关闭桌面会话”，或在服务器执行：

```bash
docker stop msds-ui-<用户ID> && docker rm msds-ui-<用户ID>
```

只删除容器不会删除用户卷 `msds_user_<用户ID>`；删除卷会丢失该用户业务数据，请先备份。

## 2. 端口约定

在线版默认对外监听：

```text
0.0.0.0:18443/tcp
```

以下端口已被服务器其他服务占用或属于保留端口，**脚本会拒绝使用**：

- TCP：22、80、443、16296
- sing-box 入站：8881–8893
- System mDNS / Avahi：5353、54059、60536
- 本机回环服务：5432、8069、8072、9120、20241、20242、46845、10251、53

在线版只需要 **一个新增 TCP 端口**，默认 18443。请不要修改、停用 Odoo 使用的 80/443，也不需要把 5432、8069、8072 暴露到公网。

## 3. 服务器要求

- Ubuntu 22.04 LTS 或 24.04 LTS，x86_64；
- 建议 2 核 CPU、4 GB 内存、至少 10 GB 可用磁盘；
- 可访问 GitHub、PyPI、Docker 官方软件源；
- root / sudo 权限；
- 服务器安全组放行选定的 TCP 端口，默认 18443。

查看系统版本：

```bash
cat /etc/os-release
docker --version
docker compose version
```

如果尚未安装 Docker，一键脚本会通过 Docker 官方 apt 源安装 Docker Engine 和 Docker Compose 插件。

## 4. 获取项目代码

登录 VPS 后：

```bash
sudo mkdir -p /opt
sudo chown "$USER":"$USER" /opt
cd /opt
git clone https://github.com/kenydey/MSDS-Generator.git msds
cd /opt/msds
```

若项目已经在服务器其他目录，直接进入包含 `deploy/ubuntu-deploy.sh` 的项目根目录即可。

确认目录：

```bash
ls deploy/
# Dockerfile  docker-compose.yml  ubuntu-deploy.sh  .env.example
```

## 5. 一键部署

推荐命令：

```bash
cd /opt/msds
sudo bash deploy/ubuntu-deploy.sh
```

脚本会：

1. 检查 Ubuntu 和 root 权限；
2. 如果未安装 Docker，安装 Docker Engine 与 Compose 插件；
3. 首次生成 `deploy/.env`，并生成随机管理员密码（不覆盖已有 `.env`）；
4. 检查 18443 是否冲突，或属于禁用端口列表；
5. 放行 UFW（仅当 UFW 已启用且监听地址为 0.0.0.0）；
6. 构建镜像并启动 `msds-web`；
7. 等待容器健康检查；
8. 打印访问地址、管理员账号和临时密码。

首次部署不要设置复杂参数也可直接运行。如需指定端口或管理员：

```bash
sudo bash deploy/ubuntu-deploy.sh \
  --port 18443 \
  --user admin \
  --password '替换为至少16位强密码'
```

查看脚本帮助：

```bash
bash deploy/ubuntu-deploy.sh --help
```

支持的选项：

| 选项 | 作用 |
|---|---|
| `--port PORT` | 修改对外端口，默认 18443；会更新 `deploy/.env` |
| `--bind ADDRESS` | 监听地址，默认 `0.0.0.0`；仅反向代理时可设 `127.0.0.1` |
| `--user USER` | 管理员用户名 |
| `--password PASS` | 管理员密码，至少 8 位，建议 16 位以上 |
| `--update` | 构建前执行 `git pull --ff-only` |
| `--tls-cert FILE` / `--tls-key FILE` | 复制证书并启用内置 HTTPS |
| `--skip-docker-install` | Docker 不存在时不自动安装 |

> 首次生成的临时密码只在终端输出一次，同时保存在 `deploy/.env`（权限 600）。请妥善保存，并在登录后立即修改密码。

## 6. 首次登录和用户管理

部署完成后终端会显示：

```text
访问地址：http://<服务器IP>:18443/
管理员：admin
首次登录临时密码：xxxxxxxx
```

也可以查看首次启动日志中的临时密码：

```bash
docker compose -f deploy/docker-compose.yml --env-file deploy/.env logs msds-web | grep 临时密码
```

登录后：

1. 点击右上角「修改密码」，修改管理员密码；
2. 管理员点击「用户管理」，创建账号：
   - `editor` 编辑员：维护产品、配方、理化性质、检索和自动填写；
   - `reviewer` 审核员：可编辑并审核签核；
   - `viewer` 只读用户；
   - `admin` 管理员：可管理用户并查看全部产品。
3. 所有用户的数据按账号隔离，管理员可查看全部产品。

## 7. 验证部署

```bash
cd /opt/msds

# 容器状态
docker compose -f deploy/docker-compose.yml --env-file deploy/.env ps

# 健康检查
curl -fsS http://127.0.0.1:18443/healthz

# 确认监听地址和端口
sudo ss -ltnp | grep 18443

# 确认未误占其他服务端口
sudo ss -ltnp | grep -E ':(22|80|443|8069|8072|9120)\b'
```

预期：

- `/healthz` 返回 `{"status":"ok"}`；
- 18443 由 Docker 代理监听；
- Odoo 的 80/443 入口保持不变。

如果云服务器有安全组或防火墙面板，需要新增放行：

```text
TCP 18443 入站（来源任意 IPv4，或按需限制来源 IP）
```

不要为了部署在线版删除或改写现有 22/80/443 规则。

## 8. HTTPS 配置

### 方式 A：直接内置 HTTPS（脚本支持）

将证书和私钥放到服务器（证书需与访问域名匹配），然后重新运行：

```bash
cd /opt/msds
sudo bash deploy/ubuntu-deploy.sh \
  --tls-cert /path/to/fullchain.pem \
  --tls-key /path/to/privkey.pem
```

脚本会复制到 `deploy/certs/`，写入以下配置：

```text
MSDS_SSL_CERTFILE=/certs/fullchain.pem
MSDS_SSL_KEYFILE=/certs/privkey.pem
MSDS_COOKIE_SECURE=1
```

访问地址变为：

```text
https://<域名或服务器IP>:18443/
```

如果使用 Let's Encrypt，需要使用 DNS-01 方式签发证书，因为服务器 80/443 已被 Odoo 占用，不能使用默认 HTTP-01 验证。也可以用 Cloudflare Origin Certificate 或其他可信证书。

### 方式 B：Cloudflare Tunnel / 已有反向代理

如果希望使用域名访问并复用现有 443：

- 把域名指向 Cloudflare；
- 新建 cloudflared 隧道或公网主机名，转发到 `http://127.0.0.1:18443`；
- 或将已有 Nginx 增加一个新的 `server_name` / 路径反向代理到 `http://127.0.0.1:18443`；
- 此时可把部署绑定地址改成仅本机：

```bash
sudo bash deploy/ubuntu-deploy.sh --bind 127.0.0.1 --port 18443
```

不要在 Nginx 中修改或覆盖现有 Odoo 的 80/443 server 配置。反代模式不需要把 18443 放开到公网。

## 9. 日常操作

在项目根目录 `/opt/msds` 执行：

```bash
# 查看状态
docker compose -f deploy/docker-compose.yml --env-file deploy/.env ps

# 查看日志（实时）
docker compose -f deploy/docker-compose.yml --env-file deploy/.env logs -f msds-web

# 最近 200 行日志
docker compose -f deploy/docker-compose.yml --env-file deploy/.env logs --tail=200 msds-web

# 重启
docker compose -f deploy/docker-compose.yml --env-file deploy/.env restart msds-web

# 停止（保留数据）
docker compose -f deploy/docker-compose.yml --env-file deploy/.env down

# 启动
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d
```

## 10. 备份与恢复

所有在线业务数据在命名卷 **`msds_data`** 中。容器内路径为 `/data`，包含 SQLite 数据库 `msds_web.sqlite3` 及导出文件等。

### 备份

建议先停止服务再备份 SQLite，避免 WAL 写入过程中复制不一致：

```bash
cd /opt/msds
mkdir -p backups
docker compose -f deploy/docker-compose.yml --env-file deploy/.env down
docker run --rm -v msds_data:/data -v "$PWD/backups:/backup" alpine \
  tar czf "/backup/msds-data-$(date +%Y%m%d-%H%M%S).tar.gz" -C /data .
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d
```

把 `backups/` 目录下载或同步到另一台机器，不要只保存在同一块磁盘。

### 恢复

> 恢复会覆盖当前数据卷内容。请先停止服务并再次备份当前数据，确认归档文件正确后再执行。

```bash
cd /opt/msds
LS=$(ls -t backups/msds-data-*.tar.gz | head -n 1)
echo "将恢复：$LS"

docker compose -f deploy/docker-compose.yml --env-file deploy/.env down
docker run --rm -v msds_data:/data -v "$PWD/backups:/backup" alpine \
  sh -c 'rm -rf /data/* && tar xzf "/backup/'"$(basename "$LS")"'" -C /data'
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d
```

恢复后登录检查产品列表并执行健康检查：

```bash
curl -fsS http://127.0.0.1:18443/healthz
```

## 11. 升级版本

推荐先备份，再更新代码并重新运行一键脚本：

```bash
cd /opt/msds
# 按上一节先完成一次备份
sudo bash deploy/ubuntu-deploy.sh --update
```

或者手动：

```bash
cd /opt/msds
git pull --ff-only
sudo bash deploy/ubuntu-deploy.sh
```

升级只会重建镜像和容器，命名卷 `msds_data` 和 `deploy/.env` 会保留。若修改过 `.env`，不要用模板覆盖它。

## 12. 常见问题

### 端口冲突

脚本检测到 18443 被其他程序占用时会停止。查看占用者：

```bash
sudo ss -ltnp | grep ':18443'
```

换一个未被占用的端口，例如 18445：

```bash
sudo bash deploy/ubuntu-deploy.sh --port 18445
```

脚本绝不会自动选用 22、80、443、16296、8881–8893 或 Odoo/sing-box 等已占用端口。

### Docker 安装失败

检查网络和 DNS：

```bash
curl -I https://download.docker.com
systemctl status docker
docker info
```

如果希望使用已有的 Docker，可先安装好 Docker 后带 `--skip-docker-install` 运行。

### 容器启动但健康检查失败

```bash
cd /opt/msds
docker compose -f deploy/docker-compose.yml --env-file deploy/.env logs --tail=200 msds-web
```

常见原因：

- `.env` 中管理员密码少于 8 位；
- 磁盘空间不足；
- Python 依赖安装失败或网络超时；
- TLS 证书路径/权限错误。

### 公网打不开

依次检查：

```bash
docker compose -f deploy/docker-compose.yml --env-file deploy/.env ps
curl -fsS http://127.0.0.1:18443/healthz
sudo ss -ltnp | grep 18443
sudo ufw status
```

还需要在云厂商安全组中放行 TCP 18443。若 `MSDS_BIND_ADDRESS` 是 `127.0.0.1`，则只能通过本机反向代理访问，不能直接访问公网 IP。

### 登录时提示密码错误

- 如果首次部署时脚本生成了临时密码，请使用终端显示或 `deploy/.env` 中的 `MSDS_ADMIN_PASSWORD`；
- 如果 `.env` 密码为空，查看首次启动日志：

```bash
docker compose -f deploy/docker-compose.yml --env-file deploy/.env logs msds-web | grep 临时密码
```

- 管理员密码已在网页中修改后，`.env` 不会自动更新；请以修改后的密码为准。

## 13. 安全清单

- 使用 16 位以上随机管理员密码，并在首次登录后修改；
- 不要将 `deploy/.env`、`deploy/certs/privkey.pem` 提交到 Git；
- 不要把 5432、8069、8072、9120 等本机服务端口改为公网监听；
- 优先使用内置 HTTPS 或 Cloudflare Tunnel/反向代理，不要长期明文暴露公网；
- 不在同一 `.env` 中存放无关服务器的密钥；
- 定期备份 `msds_data`，并把备份复制到另一台机器；
- 仅向需要的人员开放账号，按最小权限分配 editor/reviewer/viewer；
- 定期执行系统安全更新并关注 Docker 镜像更新。

## 14. 当前在线版功能范围

已迁移并可在线使用：

- 登录、用户、角色、修改密码；
- 产品、公司信息、成分表、理化性质、混合物试验数据；
- 自动检索与统一评估；
- 一键生成 16 个部分；
- 运输分类状态和 OEL 有效限值展示；
- 审核签核及修改后签核失效；
- Word/PDF 导出；
- SQLite 持久化与命名卷备份。

尚未迁移到 Web 的桌面高级功能：标签设计器、TDS 生成器、批量导出/客户交付包、文件导入预览、备份还原图形界面、审计日志查看器、数据库管理界面、图形化 API/配置管理等。桌面版继续可用，两版共享 `src/` 核心规则。

## 14.1 `.deb` 安装包与 systemd

在 Ubuntu 上可把服务器版构建为 `.deb`：

```bash
cd /opt/msds
sudo apt-get install -y dpkg-deb docker.io
VERSION=1.0.0 bash deploy/build-deb.sh
sudo apt install ./packaging/output/msds-server_1.0.0_all.deb
sudo systemctl start msds-server
sudo systemctl status msds-server
```

安装位置：

```text
/opt/msds                          项目源码与部署脚本
/usr/local/bin/msds-server         服务命令：start/stop/status/logs
/lib/systemd/system/msds-server.service
```

systemd 服务首次启动会执行一键部署并构建 Docker 镜像，输出可通过
`journalctl -u msds-server -n 100 --no-pager` 查看；服务启动后仍由 Docker 管理
网关和每用户 PySide6 会话容器。卸载软件包不会删除 Docker 数据卷 `msds_data`
和用户卷 `msds_user_<id>`，需先备份。

## 14.2 浏览器文件上传/下载面板

登录后的「原版桌面工作区」页面新增「文件上传/下载」入口：`/workspace/files`。
用户可上传文件到自己的服务器目录并从浏览器下载，上传带 CSRF、大小限制和用户隔离。
当前该面板使用网关 `/data/users/<id>/files` 目录，桌面会话的文件共享桥和自动导出同步
仍将随后续版本完善。

## 15. 本地开发运行

```bash
pip install -r web/requirements.txt

# Linux/macOS
MSDS_DATA_DIR=./web_data MSDS_ADMIN_PASSWORD='至少8位密码' python -m web.app

# Windows PowerShell
$env:MSDS_DATA_DIR = ".\web_data"
$env:MSDS_ADMIN_PASSWORD = "至少8位密码"
python -m web.app
```

访问 `http://127.0.0.1:18443/`。

## 16. 卸载

仅停止并删除容器（保留数据卷）：

```bash
cd /opt/msds
docker compose -f deploy/docker-compose.yml --env-file deploy/.env down
```

警告：下面命令会删除业务数据卷，不可恢复，除非已有备份：

```bash
docker compose -f deploy/docker-compose.yml --env-file deploy/.env down -v
```
