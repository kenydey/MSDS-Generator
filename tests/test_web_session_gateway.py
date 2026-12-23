# -*- coding: utf-8 -*-
"""原版桌面会话网关：登录后启动/停止会话的轻量回归测试。"""

import re
import sys
import types
from types import SimpleNamespace

from tests.test_web_app import web_client  # pytest fixture


def _login(client, username="admin", password="AdminPass123!"):
    return client.post(
        "/login", data={"username": username, "password": password}, follow_redirects=False
    )


def test_workspace_disabled_shows_explanation(web_client):
    from web import db
    from tests.test_web_app import _login as login_with_csrf
    login_with_csrf(web_client)
    page = web_client.get("/workspace")
    assert page.status_code == 200
    assert "尚未启用" in page.text


def test_workspace_login_starts_pyside_session_and_stop(web_client, monkeypatch):
    from web import app as web_app
    monkeypatch.setenv("MSDS_SESSION_ENABLED", "1")
    calls = {"start": 0, "stop": 0}
    runtime = SimpleNamespace(
        token="TESTTOKEN", user_id=1, container_name="msds-ui-1",
        username="admin", created_at=0, last_seen=0,
    )

    class FakeManager:
        def ensure_session(self, user_id, username):
            calls["start"] += 1
            assert user_id == 1 and username == "admin"
            return runtime

        def get_by_token(self, token):
            return runtime if token == "TESTTOKEN" else None

        def stop_user(self, user_id):
            calls["stop"] += 1

    monkeypatch.setattr(web_app, "get_session_manager", lambda: FakeManager())
    r = _login(web_client)
    assert r.status_code == 303
    assert r.headers["location"].startswith("/workspace")
    page = web_client.get("/workspace")
    assert page.status_code == 200
    assert "/session/TESTTOKEN/vnc.html?autoconnect=true" in page.text
    assert calls["start"] == 1
    csrf = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)
    # 另一用户即使拿到 token 也不能访问会话代理
    from web import db
    assert db.create_user("other", "OtherPass123!", role="editor") is not None
    from fastapi.testclient import TestClient
    with TestClient(web_app.app) as other:
        _login(other, "other", "OtherPass123!")
        blocked = other.get("/session/TESTTOKEN/vnc.html")
        assert blocked.status_code == 403
    r = web_client.post("/workspace/stop", data={"csrf_token": csrf}, follow_redirects=False)
    assert r.status_code == 303
    assert calls["stop"] == 1


def test_docker_session_manager_reuses_user_container_and_stops(monkeypatch):
    from web.session_runtime import DockerSessionManager, reset_session_manager_for_tests
    reset_session_manager_for_tests()
    events = {"run": 0, "stop": 0, "remove": 0}

    class FakeContainer:
        def __init__(self, name):
            self.name = name
            self.status = "running"

        def reload(self):
            pass

        def start(self):
            pass

        def stop(self, timeout=10):
            events["stop"] += 1

        def remove(self, force=True):
            events["remove"] += 1

    class FakeContainers:
        def __init__(self):
            self.items = {}

        def get(self, name):
            if name not in self.items:
                raise RuntimeError("not found")
            return self.items[name]

        def run(self, image, **kwargs):
            events["run"] += 1
            assert image == "msds-session:test"
            assert kwargs["name"] == "msds-ui-7"
            assert kwargs["network"] == "msds_net_test"
            assert kwargs["volumes"]["msds_user_7"]["bind"] == "/data"
            c = FakeContainer(kwargs["name"])
            self.items[kwargs["name"]] = c
            return c

    class FakeVolumes:
        def get(self, name):
            raise RuntimeError("not found")

        def create(self, name, labels=None):
            return SimpleNamespace(name=name)

    shared_containers = FakeContainers()

    class FakeClient:
        def __init__(self):
            self.containers = shared_containers
            self.volumes = FakeVolumes()

        def close(self):
            pass

    fake_docker = types.SimpleNamespace(from_env=lambda: FakeClient())
    monkeypatch.setitem(sys.modules, "docker", fake_docker)
    monkeypatch.setenv("MSDS_SESSION_IMAGE", "msds-session:test")
    monkeypatch.setenv("MSDS_SESSION_NETWORK", "msds_net_test")
    manager = DockerSessionManager()
    first = manager.ensure_session(7, "alice")
    second = manager.ensure_session(7, "alice")
    assert first.token == second.token
    assert events["run"] == 1
    manager.stop_user(7)
    assert events["stop"] == 1 and events["remove"] == 1
    assert manager.get_for_user(7) is None
