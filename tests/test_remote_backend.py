# -*- coding: utf-8 -*-
"""Windows 本地数据类远程模式、缓存与冲突回归测试。"""

from pathlib import Path

import pytest

from src.remote_api_client import RemoteAPIError


class FakeClient:
    def __init__(self):
        self.docs = {"company_config.json": (1, {"companies": []}), "formula_config.json": (1, {"formulas": []})}

    def get_document(self, name):
        if name not in self.docs:
            raise RemoteAPIError(404, "not found")
        rev, content = self.docs[name]
        return {"name": name, "revision": rev, "content": content}

    def put_document(self, name, content, expected):
        current = self.docs.get(name, (0, None))[0]
        if expected != current:
            raise RemoteAPIError(409, {"current_revision": current})
        self.docs[name] = (current + 1, content)
        return {"name": name, "revision": current + 1}


@pytest.fixture
def remote_env(tmp_path, monkeypatch):
    from src import remote_backend
    monkeypatch.setenv("MSDS_REMOTE_CONFIG", str(tmp_path / "connection.json"))
    monkeypatch.setenv("MSDS_REMOTE_CACHE_DIR", str(tmp_path / "cache"))
    remote_backend.save_connection("https://example.test", "token", "alice")
    fake = FakeClient()
    monkeypatch.setattr(remote_backend, "get_client", lambda: fake)
    return fake, tmp_path


def test_company_config_and_ingredients_use_remote_documents(remote_env):
    fake, tmp_path = remote_env
    from src.company_config_database import CompanyConfigDatabase
    from src.ingredient_manager import IngredientManager
    db = CompanyConfigDatabase(tmp_path / "localdb")
    db.upsert_by_company_name("远程公司", {"地址": "服务器地址"})
    assert fake.docs["company_config.json"][0] == 2
    db2 = CompanyConfigDatabase(tmp_path / "localdb2")
    assert db2.get_by_company_name("远程公司")["地址"] == "服务器地址"
    mgr = IngredientManager(tmp_path / "ingredients.json")
    mgr.add_ingredient("丙酮", "Acetone", "67-64-1", "100%")
    assert fake.docs["ingredients.json"][1][0]["cas_number"] == "67-64-1"
    mgr2 = IngredientManager(tmp_path / "other.json")
    mgr2.load()
    assert mgr2.get_all()[0]["chinese_name"] == "丙酮"
    assert not (tmp_path / "ingredients.json").exists()  # 远程模式不写旧本地数据文件


def test_formula_remote_and_conflict_queue(remote_env):
    fake, tmp_path = remote_env
    from src import remote_backend
    from src.formula_database import FormulaDatabase
    db = FormulaDatabase(tmp_path / "localdb")
    db.add_record({"公司名称": "A", "产品名称": "P1", "成分列表": []})
    assert fake.docs["formula_config.json"][0] == 2
    # 另一客户端更新服务器，本地使用旧 revision 保存时进入冲突队列
    fake.docs["formula_config.json"] = (3, {"formulas": [{"公司名称": "A", "产品名称": "服务器版"}]})
    db.add_record({"公司名称": "A", "产品名称": "本地版", "成分列表": []})
    assert (tmp_path / "cache" / "pending" / "formula_config.json").exists()
    st = remote_backend.get_status()
    assert "formula_config.json" in st["pending_conflicts"]
    # 明确选择采用服务器版本
    out = remote_backend.resolve_conflict("formula_config.json", "pull")
    assert out["resolution"] == "server"
    assert not (tmp_path / "cache" / "pending" / "formula_config.json").exists()
    db2 = FormulaDatabase(tmp_path / "localdb")
    assert db2.rows[0]["产品名称"] == "服务器版"
