# -*- coding: utf-8 -*-
"""dependency_manager 单元测试"""

from importlib.metadata import PackageNotFoundError
from unittest import mock

import pytest

from src import dependency_manager as dm


@pytest.fixture(autouse=True)
def _clear_cache():
    dm.clear_package_cache()
    yield
    dm.clear_package_cache()


def test_python_docx_detected_via_metadata():
    with mock.patch("src.dependency_manager.version", return_value="1.2.0"):
        assert dm.check_package_installed("python-docx>=0.8.11", use_cache=False) is True


def test_python_docx_not_misdetected_by_wrong_import():
    """metadata 有版本时不应依赖错误的 python_docx 导入。"""
    with mock.patch("src.dependency_manager.version", return_value="1.2.0"):
        with mock.patch("src.dependency_manager._is_importable", return_value=False):
            assert dm.check_package_installed("python-docx", use_cache=False) is True


def test_pillow_fallback_via_import_override():
    with mock.patch("src.dependency_manager.version", side_effect=PackageNotFoundError()):
        with mock.patch("src.dependency_manager._is_importable") as find_spec:
            find_spec.side_effect = lambda name: name == "PIL"
            assert dm.check_package_installed("Pillow>=10.0.0", use_cache=False) is True


def test_missing_package_returns_false():
    with mock.patch("src.dependency_manager._is_installed_via_metadata", return_value=False):
        with mock.patch("src.dependency_manager._is_installed_via_import", return_value=False):
            with mock.patch("src.dependency_manager._is_installed_via_pip_show", return_value=False):
                assert dm.check_package_installed("nonexistent-pkg-xyz", use_cache=False) is False


def test_cache_used_when_enabled():
    with mock.patch("src.dependency_manager._is_installed_via_metadata", return_value=True) as meta:
        assert dm.check_package_installed("pandas>=2.0.0", use_cache=True) is True
        assert dm.check_package_installed("pandas>=2.0.0", use_cache=True) is True
        assert meta.call_count == 1


def test_clear_cache_allows_recheck():
    with mock.patch("src.dependency_manager._is_installed_via_metadata", side_effect=[True, False]):
        with mock.patch("src.dependency_manager._is_installed_via_import", return_value=False):
            with mock.patch("src.dependency_manager._is_installed_via_pip_show", return_value=False):
                assert dm.check_package_installed("fake-pkg-clear-cache", use_cache=True) is True
                dm.clear_package_cache()
                assert dm.check_package_installed("fake-pkg-clear-cache", use_cache=True) is False


def test_invalidate_package_cache():
    with mock.patch("src.dependency_manager._is_installed_via_metadata", side_effect=[True, False]):
        with mock.patch("src.dependency_manager._is_installed_via_import", return_value=False):
            with mock.patch("src.dependency_manager._is_installed_via_pip_show", return_value=False):
                assert dm.check_package_installed("fake-pkg-invalidate", use_cache=True) is True
                dm.invalidate_package_cache("fake-pkg-invalidate>=1.0")
                assert dm.check_package_installed("fake-pkg-invalidate", use_cache=True) is False


def test_install_success_updates_cache():
    with mock.patch("src.dependency_manager.subprocess.run") as run:
        run.return_value = mock.Mock(returncode=0, stderr="", stdout="")
        with mock.patch("src.dependency_manager._is_installed_via_metadata", return_value=False):
            with mock.patch("src.dependency_manager._is_installed_via_import", return_value=False):
                with mock.patch("src.dependency_manager._is_installed_via_pip_show", return_value=False):
                    assert dm.check_package_installed("fake-pkg-install", use_cache=True) is False
        ok, _ = dm.install_package("fake-pkg-install>=1.0")
        assert ok is True
        assert dm.check_package_installed("fake-pkg-install", use_cache=True) is True


def test_frozen_pip_show_does_not_spawn(monkeypatch):
    """打包环境不能通过 MSDSGenerator.exe -m pip show 递归启动 GUI。"""
    monkeypatch.setattr(dm.sys, "frozen", True, raising=False)
    with mock.patch("src.dependency_manager.subprocess.run") as run:
        assert dm._is_installed_via_pip_show("camelot") is False
        run.assert_not_called()


def test_frozen_install_refused(monkeypatch):
    monkeypatch.setattr(dm.sys, "frozen", True, raising=False)
    with mock.patch("src.dependency_manager.subprocess.run") as run:
        ok, msg = dm.install_package("camelot")
        assert ok is False
        assert "打包" in msg
        run.assert_not_called()


def test_normalize_dist_name():
    assert dm._normalize_dist_name("PyMuPDF") == "pymupdf"
    assert dm._normalize_dist_name("python_docx") == "python-docx"
