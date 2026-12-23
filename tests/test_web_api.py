# -*- coding: utf-8 -*-
"""服务器 API、版本冲突、文档同步和文件桥测试。"""

import io

from tests.test_web_app import web_client  # pytest fixture


def _token(client):
    r = client.post("/api/v1/auth/login", json={"username": "admin", "password": "AdminPass123!"})
    assert r.status_code == 200, r.text
    return r.json()["token"]


def test_api_token_products_optimistic_lock(web_client):
    client = web_client
    token = _token(client)
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/v1/me", headers=headers).json()["username"] == "admin"
    assert client.get("/api/v1/products").status_code == 401
    r = client.post("/api/v1/products", headers=headers, json={
        "name": "API 测试产品", "company": "测试公司", "version": "1.0",
        "ingredients": [{"chinese_name": "丙酮", "cas_number": "67-64-1", "concentration": "100%"}],
        "sections": {"section1": [{"label": "产品名称", "value": "API 测试产品"}]},
    })
    assert r.status_code == 201, r.text
    product = r.json()
    assert product["revision"] == 1
    pid = product["id"]
    r = client.put(f"/api/v1/products/{pid}", headers={**headers, "If-Match": "1"}, json={
        "name": "API 修改产品", "company": "测试公司", "version": "1.0",
        "ingredients": product["ingredients"], "sections": product["sections"],
    })
    assert r.status_code == 200, r.text
    assert r.json()["revision"] == 2
    # 旧 revision 的修改被拒绝，不能覆盖服务器更新
    r = client.put(f"/api/v1/products/{pid}", headers={**headers, "If-Match": "1"}, json={
        "name": "陈旧客户端覆盖", "company": "测试公司", "version": "1.0",
    })
    assert r.status_code == 409
    assert r.json()["detail"]["current_revision"] == 2
    # 缺少版本也拒绝
    r = client.put(f"/api/v1/products/{pid}", headers=headers, json={"name": "缺少版本"})
    assert r.status_code == 428


def test_api_documents_document_sync_and_files(web_client, tmp_path):
    client = web_client
    token = _token(client)
    headers = {"Authorization": f"Bearer {token}"}
    r = client.put("/api/v1/documents/company_config.json", headers={**headers, "If-Match": "0"}, json={
        "content": {"companies": [{"公司名称": "测试公司"}]},
    })
    assert r.status_code == 200, r.text
    assert r.json()["revision"] == 1
    doc = client.get("/api/v1/documents/company_config.json", headers=headers).json()
    assert doc["content"]["companies"][0]["公司名称"] == "测试公司"
    r = client.put("/api/v1/documents/company_config.json", headers={**headers, "If-Match": "0"}, json={"content": {}})
    assert r.status_code == 409
    # 文件上传下载桥，带大小限制外的正常路径
    r = client.post("/api/v1/files", headers=headers, files={"file": ("配方.txt", b"hello-file")})
    assert r.status_code == 201, r.text
    files = client.get("/api/v1/files", headers=headers).json()
    assert any(f["name"] == "配方.txt" for f in files)
    r = client.get("/api/v1/files/%E9%85%8D%E6%96%B9.txt", headers=headers)
    assert r.status_code == 200 and r.content == b"hello-file"
    # 路径穿越文件名被规范为纯文件名，不会逃出用户目录
    r = client.post("/api/v1/files", headers=headers, files={"file": ("../evil.txt", b"safe")})
    assert r.status_code == 201
    assert r.json()["name"] == "evil.txt"


def test_workspace_browser_file_upload_download_panel(web_client):
    client = web_client
    r = client.post("/login", data={"username": "admin", "password": "AdminPass123!"}, follow_redirects=False)
    assert r.status_code == 303
    page = client.get("/workspace/files")
    assert page.status_code == 200
    import re
    csrf = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)
    r = client.post(
        "/workspace/files",
        data={"csrf_token": csrf},
        files={"file": ("来自浏览器.txt", b"browser-upload")},
        follow_redirects=False,
    )
    assert r.status_code == 303
    page = client.get("/workspace/files")
    assert "来自浏览器.txt" in page.text
    r = client.get("/workspace/files/来自浏览器.txt")
    assert r.status_code == 200 and r.content == b"browser-upload"
    # 缺少 CSRF 的上传被拒绝
    r = client.post("/workspace/files", files={"file": ("bad.txt", b"x")})
    assert r.status_code == 403


def test_normalized_migration_from_json_documents(web_client):
    from web import normalized
    client = web_client
    token = _token(client)
    headers = {"Authorization": f"Bearer {token}"}
    docs = {
        "formula_config.json": {"formulas": [{"公司名称": "A", "产品名称": "P", "版本号": "1.0"}]},
        "msds_config.json": {"msds_list": [{"公司名称": "A", "产品名称": "P", "版本号": "1.0", "审核人": "reviewer"}]},
        "tds_config.json": {"tds_list": [{"公司名称": "A", "产品名称": "P", "版本号": "1.0"}]},
        "label_config.json": {"label_list": [{"公司名称": "A", "产品名称": "P", "版本号": "1.0"}]},
        "audit_log.json": [{"time": "2026-01-01T00:00:00", "event_type": "save", "doc_type": "msds", "doc_id": "1", "user": "alice"}],
    }
    for name, content in docs.items():
        r = client.put(f"/api/v1/documents/{name}", headers={**headers, "If-Match": "0"}, json={"content": content})
        assert r.status_code == 200, r.text
    migrated, counts = normalized.migrate_user(1)
    assert counts["formula_versions"] == 1
    assert counts["msds_versions"] == 1
    assert counts["tds_versions"] == 1
    assert counts["label_versions"] == 1
    assert counts["audit_events"] == 1
    assert counts["review_records"] == 1
    v = normalized.validate_migration(1)
    assert v["ok"] is True
    # 再迁移一次不会重复插入
    normalized.migrate_user(1)
    assert normalized.normalized_counts(1)["formula_versions"] == 1


def test_dual_write_and_normalized_read_api(web_client, monkeypatch):
    monkeypatch.setenv("MSDS_STORAGE_MODE", "dual")
    client = web_client
    token = _token(client)
    headers = {"Authorization": f"Bearer {token}"}
    r = client.put("/api/v1/documents/formula_config.json", headers={**headers, "If-Match": "0"}, json={
        "content": {"formulas": [{"公司名称": "双写公司", "产品名称": "双写产品", "版本号": "2.0"}]},
    })
    assert r.status_code == 200
    status = client.get("/api/v1/normalized-status", headers=headers).json()
    assert status["storage_mode"] == "dual" and status["dual_write_enabled"] is True
    assert status["counts"]["formula_versions"] == 1
    versions = client.get("/api/v1/normalized/formula", headers=headers).json()
    assert versions["items"][0]["data"]["产品名称"] == "双写产品"
    r = client.post("/api/v1/files", headers=headers, files={"file": ("asset.txt", b"asset")})
    assert r.status_code == 201
    assert client.get("/api/v1/normalized-status", headers=headers).json()["counts"]["file_assets"] == 1
