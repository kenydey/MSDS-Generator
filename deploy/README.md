# MSDS Generator 在线版部署

## 端口约定

在线版默认使用 **18443/tcp**，不使用以下已被占用的端口：

`22、80、443、16296`，sing-box 的 `8881–8893`，`5353`、`54059`、`60536`，
以及本机回环服务端口 `5432、8069、8072、9120、20241、20242、46845、10251、53`。

可通过 `.env` 的 `MSDS_HOST_PORT` 调整对外端口，容器内部始终监听 `18443`。

## Ubuntu 部署

环境：Ubuntu 22.04/24.04，Docker Engine + Docker Compose 插件，建议至少 2 核 4 GB 内存、10 GB 可用磁盘。

```bash
cd /opt/msds
cp deploy/.env.example deploy/.env
# 编辑 deploy/.env，设置 MSDS_ADMIN_PASSWORD 等
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build
docker compose -f deploy/docker-compose.yml --env-file deploy/.env ps
curl http://127.0.0.1:18443/healthz
```

浏览器访问：

```text
http://<服务器IP>:18443/
```

本地源码运行（不打包、不启动 Docker）：

```bash
pip install -r web/requirements.txt
MSDS_DATA_DIR=./web_data MSDS_ADMIN_PASSWORD='请改成至少8位' python -m web.app
```

如果使用 HTTPS，推荐二选一：

1. 把 TLS 证书放入 `deploy/certs/`，取消 `docker-compose.yml` 中 certs 挂载注释，并在 `.env` 设置
   `MSDS_SSL_CERTFILE=/certs/fullchain.pem`、`MSDS_SSL_KEYFILE=/certs/privkey.pem`、
   `MSDS_COOKIE_SECURE=1`；
2. 由现有反向代理或 Cloudflare Tunnel 转发到 `127.0.0.1:18443`（不要把 18443 直接暴露到公网）。

不要复用已被 Odoo 占用的 80/443 端口。

## 数据与备份

所有在线业务数据保存在 Docker 命名卷 `msds_data`（容器内 `/data`）：

```bash
docker run --rm -v msds_data:/data -v "$PWD/backups:/backup" alpine \
  tar czf /backup/msds-data-$(date +%F).tar.gz -C /data .
```

恢复时把归档解压回一个新的 `msds_data` 卷，再启动容器。

## 用户和权限

- 首次启动根据 `.env` 创建管理员；未设置密码时会生成临时密码并打印到容器日志。
- 管理员登录后打开“用户管理”创建编辑员、审核员、只读用户。
- 修改产品/配方/理化性质/章节会使已有审核签核失效，需要重新审核后才能导出。

## 当前在线 MVP 范围

已支持：登录、用户与角色、产品/成分/理化性质/混合物试验数据、后台自动检索与评估、
16 部分自动填写、运输分类展示、OEL 有效限值、章节 JSON 编辑、审核签核、Word/PDF 导出、健康检查。

尚未迁移到 Web 的桌面高级功能：标签设计器、TDS、批量导出/交付包、备份还原界面、
文件导入预览、审计日志查看器、OSHA 抓取界面等，后续阶段迁移。
