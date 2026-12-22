# -*- coding: utf-8 -*-
"""在线版 FastAPI 核心工作流与权限回归测试。"""

import re
from urllib.parse import unquote, urlencode

import pytest


@pytest.fixture
def web_client(tmp_path, monkeypatch):
    monkeypatch.setenv("MSDS_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("MSDS_ADMIN_USER", "admin")
    monkeypatch.setenv("MSDS_ADMIN_PASSWORD", "AdminPass123!")
    from fastapi.testclient import TestClient
    from web.app import app
    with TestClient(app) as c:
        yield c


def _login(client, username="admin", password="AdminPass123!"):
    r = client.post("/login", data={"username": username, "password": password}, follow_redirects=False)
    assert r.status_code == 303
    page = client.get("/")
    assert page.status_code == 200
    m = re.search(r'name="csrf_token" value="([^"]+)"', page.text)
    assert m
    return m.group(1)


def test_web_workflow_login_save_retrieve_fill_review_and_export(web_client, monkeypatch):
    from web import db
    client = web_client
    csrf = _login(client)
    r = client.post(
        "/products/create",
        data={"csrf_token": csrf, "name": "在线测试产品", "company": "测试公司"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    location = r.headers["location"]
    pid = int(re.search(r"/products/(\d+)", location).group(1))

    # 保存配方、企业字段、理化性质和混合物试验数据
    form = [
        ("csrf_token", csrf), ("name", "在线测试产品"), ("name_en", "Online Test"),
        ("company", "测试公司"), ("version", "2.0"), ("revision_date", "2026-12-22"),
        ("address", "测试地址"), ("phone", "123"), ("email", "a@example.com"),
        ("emergency_phone", "119"), ("product_code", "WEB-001"),
        ("ing_cn", "测试物质"), ("ing_en", "Test Substance"),
        ("ing_cas", "67-64-1"), ("ing_conc", "100%"), ("ing_hazard", "危险化学品"),
        ("prop_label", "外观"), ("prop_value", "无色液体"),
        ("physical_test_data_json", "{}"),
    ]
    r = client.post(
        f"/products/{pid}/save", content=urlencode(form),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        follow_redirects=False,
    )
    assert r.status_code == 303

    def fake_retrieve(identifier, identifier_type="auto", use_cache=True):
        return {
            "raw": {"ghs_classification_list": ["Eye Irrit. 2"], "h_codes": ["H319"]},
            "section2": {"GHS分类": "Eye Irrit. 2", "H代码": "H319"},
            "source": "测试数据",
        }

    import src.msds_auto_retrieve as mar
    monkeypatch.setattr(mar, "retrieve_for_msds", fake_retrieve)
    r = client.post(f"/products/{pid}/retrieve", data={"csrf_token": csrf}, follow_redirects=False)
    assert r.status_code == 303
    page = client.get(f"/products/{pid}")
    assert page.status_code == 200
    assert "不适用（非危险货物）" in page.text
    assert "无法判定" not in page.text
    product = db.product_to_dict(db.get_product(pid))
    assert all(
        str(r.get("限值") or "").strip() not in ("", "无资料")
        for r in product["retrieval"]["oel_rows"]
    )  # 纯占位 OEL 不进入结果或第8部分

    r = client.post(f"/products/{pid}/fill", data={"csrf_token": csrf}, follow_redirects=False)
    assert r.status_code == 303
    product = db.product_to_dict(db.get_product(pid))
    assert len(product["sections"]) == 16
    assert product["sections"]["section1"][0]["value"] == "在线测试产品"
    assert product["sections"]["section9"][0]["value"] == "无色液体"
    oel_text = next(r["value"] for r in product["sections"]["section8"] if r["label"] == "职业接触限值")
    assert "无资料" not in oel_text
    assert any(r["label"] == "运输危险类别" or r["value"] == "不适用（非危险货物）" for r in product["sections"]["section14"])

    # 未签核不能导出
    r = client.get(f"/products/{pid}/export/docx")
    assert r.status_code == 409
    r = client.post(f"/products/{pid}/review", data={"csrf_token": csrf}, follow_redirects=False)
    assert r.status_code == 303
    r = client.get(f"/products/{pid}/export/docx")
    assert r.status_code == 200
    assert len(r.content) > 1000

    # 其他用户的数据隔离
    assert db.create_user("editor2", "EditorPass123!", role="editor") is not None
    from fastapi.testclient import TestClient
    from web.app import app
    with TestClient(app) as other:
        _login(other, "editor2", "EditorPass123!")
        assert other.get(f"/products/{pid}").status_code == 403
        assert other.get("/").status_code == 200


def test_web_csrf_and_health_checks(web_client):
    client = web_client
    assert client.get("/healthz").status_code == 200
    assert client.get("/readyz").status_code == 200
    r = client.post("/products/create", data={"name": "no-csrf"}, follow_redirects=False)
    assert r.status_code == 303  # 未登录时重定向登录
    _login(client)
    r = client.post("/products/create", data={"name": "no-csrf"}, follow_redirects=False)
    assert r.status_code == 403


def test_web_export_workflow_rejects_after_section_edit(web_client, monkeypatch):
    from web import db
    client = web_client
    csrf = _login(client)
    pid = db.create_product(
        int(db.get_user_by_username("admin")["id"]),
        company="测试公司", name="测试", version="1.0",
        ingredients_json="[]", sections_json='{"section1":[{"label":"产品名称","value":"旧值"}]}',
    )
    r = client.post(f"/products/{pid}/review", data={"csrf_token": csrf}, follow_redirects=False)
    assert r.status_code == 303
    r = client.get(f"/products/{pid}/export/docx")
    assert r.status_code == 200
    r = client.post(
        f"/products/{pid}/sections",
        data={"csrf_token": csrf, "sections_json": '{"section1":[{"label":"产品名称","value":"新值"}]}'},
        follow_redirects=False,
    )
    assert r.status_code == 303
    product = db.product_to_dict(db.get_product(pid))
    assert product["reviewed_fingerprint"] == ""
    assert client.get(f"/products/{pid}/export/docx").status_code == 409


def test_web_change_password(web_client):
    client = web_client
    csrf = _login(client)
    page = client.get("/account/password")
    assert page.status_code == 200
    r = client.post(
        "/account/password",
        data={
            "csrf_token": csrf, "old_password": "AdminPass123!",
            "new_password": "NewAdminPass456!", "confirm_password": "NewAdminPass456!",
        },
        follow_redirects=False,
    )
    assert r.status_code == 303
    client.cookies.clear()
    r = client.post(
        "/login", data={"username": "admin", "password": "AdminPass123!"}, follow_redirects=False
    )
    assert r.headers["location"].startswith("/login")
    r = client.post(
        "/login", data={"username": "admin", "password": "NewAdminPass456!"}, follow_redirects=False
    )
    assert r.status_code == 303
    assert "登录成功" in unquote(r.headers["location"])
