# Windows 客户端远程 API 模式

Windows 客户端不直接连接 PostgreSQL/SQLite，而是通过 HTTPS API 访问服务器数据。API 入口与在线版共用安全端口（默认 `18443`），前缀 `/api/v1`。

## 认证

```http
POST /api/v1/auth/login
Content-Type: application/json

{"username":"admin","password":"***","days":30}
```

返回 Bearer token。后续请求带：

```http
Authorization: Bearer <token>
```

或 `X-API-Token: <token>`。Token 只存服务器数据库，可吊销/过期，不向客户端下发数据库密码。

## 产品 API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/v1/me` | 当前用户 |
| GET | `/api/v1/products` | 产品列表 |
| POST | `/api/v1/products` | 创建产品（含成分/理化性质/章节） |
| GET | `/api/v1/products/{id}` | 获取当前产品与 `revision` |
| PUT | `/api/v1/products/{id}` | 更新产品，必须带 `If-Match: <revision>` |
| DELETE | `/api/v1/products/{id}` | 删除产品 |

更新使用乐观锁：

- 每次更新服务器将 `revision + 1`；
- 客户端用旧 revision 提交会收到 `409 Conflict` 和服务器最新 revision；
- 冲突时客户端不得静默覆盖，应重新拉取、合并后再提交；
- 更新会清除旧的审核签核，需重新审核后才能导出。

## 用户文档同步 API（桌面配置/数据库文件逐步迁移）

由于桌面版很多模块当前读写 JSON 配置文件，提供按用户的文档存储作为迁移桥梁：

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/v1/documents` | 文档列表及 revision |
| GET | `/api/v1/documents/{name}` | 获取 JSON 文档 |
| PUT | `/api/v1/documents/{name}` | 保存文档；带 `If-Match: revision`，首次为 0 |

文档按用户隔离，名字只允许字母、数字、`._-`。

## 文件上传下载桥

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/v1/files` | 当前用户的服务器文件 |
| POST | `/api/v1/files` | multipart `file` 上传，默认 50 MB 上限 |
| GET | `/api/v1/files/{name}` | 下载文件 |

文件保存到服务器数据目录 `users/<user_id>/files/`，不使用用户提供的路径拼接，拒绝路径穿越和符号链接覆盖。

## 命令行/Windows 客户端 SDK

新增 `src/remote_api_client.py`，Windows 客户端后续通过它调用 API：

```powershell
$env:MSDS_API_USER = "admin"
$env:MSDS_API_PASSWORD = "***"

python -m src.remote_api_client --server https://msds.example.com:18443 list-products
python -m src.remote_api_client --server https://msds.example.com:18443 login
python -m src.remote_api_client --server https://msds.example.com:18443 pull-docs --dir .\remote_docs
python -m src.remote_api_client --server https://msds.example.com:18443 push-docs --dir .\remote_docs
python -m src.remote_api_client --server https://msds.example.com:18443 upload .\local.xlsx
python -m src.remote_api_client --server https://msds.example.com:18443 download remote.xlsx --out .\remote.xlsx
```

`pull-docs`/`push-docs` 使用本地 `.remote_revisions.json` 保存服务器 revision；推送冲突的文档记录在 `conflicted` 中，不会覆盖服务器。

当前阶段：

- API 认证、用户隔离、产品 CRUD、文档乐观锁、文件上传下载已实现并测试；
- `IngredientManager`、`FormulaDatabase`、`CompanyConfigDatabase`、`ProductArchive` 已支持远程模式：检测到服务器连接配置后，`load()/save()` 自动通过文档 API 同步，保留本地离线缓存；发生 revision 冲突时写入 `pending/` 队列，不覆盖服务器；
- Windows 桌面版「工具 → 服务器连接…」可登录服务器、查看在线/离线状态和待同步冲突，并处理冲突（采用服务器版本或明确确认后用本地版本覆盖）；
- 本地无连接配置时仍按原有本地 JSON 文件模式工作；
- 剩余数据管理模块和 39 个对话框的逐项远程化/一致性验收继续在后续阶段完成。

本地迁移：

```powershell
python scripts/migrate_local_to_server.py --server https://msds.example.com:18443 --user admin --password *** --root .
```

迁移脚本只处理已知业务 JSON 文件，不覆盖服务器已有文档；建议先 `--dry-run`。

## 规范化服务器模型与迁移

服务器新增规范化表：

- `formula_versions`、`msds_versions`、`tds_versions`、`label_versions`：按用户及公司/产品/产品ID/版本自然键保存版本 JSON；
- `review_records`：从 MSDS 审核人/时间/指纹抽取的审核记录；
- `audit_events`：从 `audit_log.json` 导入去重后的审计事件；
- `file_assets`：用户文件资产登记（大小、SHA-256、路径）；
- `user_templates`：用户模板。

执行迁移并校验数量：

```bash
docker compose -f deploy/docker-compose.yml --env-file deploy/.env exec msds-web \
  python -m web.normalized --all
```

迁移重复执行按自然键 upsert；校验会逐项比较文档行数与规范化表行数，不一致返回非零。
`MSDS_STORAGE_MODE=dual` 用于后续双写/灰度切换（当前默认 `documents`，仍以 JSON 文档桥为主）。
