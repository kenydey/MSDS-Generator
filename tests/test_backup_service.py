# -*- coding: utf-8 -*-
"""备份目录与备份/还原服务测试。"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from src.backup_catalog import (
    API_ITEM_ID,
    api_selection_id,
    build_catalog,
    get_item,
)
from src.backup_service import (
    BackupError,
    BackupPasswordRequired,
    create_backup,
    inspect_backup,
    restore_backup,
)


def _setup(tmp_path: Path):
    root = tmp_path / "app"
    home = tmp_path / "home"
    (root / "chemical_database" / "label_assets").mkdir(parents=True)
    (root / "chemical_database" / "templates").mkdir(parents=True)
    (root / "ghs_templates").mkdir(parents=True)
    home.mkdir(parents=True)
    (root / "chemical_database" / "msds_config.json").write_text('{"v":1}', encoding="utf-8")
    (root / "chemical_database" / "label_assets" / "a.txt").write_text("asset", encoding="utf-8")
    (root / "chemical_database" / "label_assets" / "keep.txt").write_text("keep", encoding="utf-8")
    (root / "keyword_map.json").write_text('{"k":1}', encoding="utf-8")
    (root / ".env").write_text(
        "CAS_COMMON_CHEMISTRY_API_KEY=abc\nEPA_CTX_API_KEY=xyz\nOTHER=1\n",
        encoding="utf-8",
    )
    (home / ".msds_default.json").write_text('{"default":1}', encoding="utf-8")
    return root, home


def test_catalog_defaults(tmp_path: Path):
    root, home = _setup(tmp_path)
    items = build_catalog(root, home)
    label_assets = get_item(items, "database.label_assets")
    audit = get_item(items, "audit.operations")
    api = get_item(items, API_ITEM_ID)
    assert label_assets is not None and label_assets.default_selected is False
    assert audit is not None and audit.default_selected is False
    assert api is not None
    assert "CAS_COMMON_CHEMISTRY_API_KEY" in api.keys


def test_backup_restore_file_dir_env(tmp_path: Path):
    root, home = _setup(tmp_path)
    out = tmp_path / "backup.zip"
    ids = [
        "database.msds",
        "database.label_assets",
        "config.keyword_map",
        "config.user_default",
        api_selection_id("CAS_COMMON_CHEMISTRY_API_KEY"),
    ]
    result = create_backup(ids, out, project_root=root, home=home)
    assert result.path.exists()
    assert result.item_count == 5

    manifest = inspect_backup(out)
    ids_in_manifest = {e.id for e in manifest.entries}
    assert "database.msds" in ids_in_manifest
    assert API_ITEM_ID in ids_in_manifest
    assert manifest.total_files >= 5

    (root / "chemical_database" / "msds_config.json").write_text('{"v":2}', encoding="utf-8")
    (root / "chemical_database" / "label_assets" / "a.txt").write_text("changed", encoding="utf-8")
    (root / "keyword_map.json").write_text('{"k":2}', encoding="utf-8")
    (home / ".msds_default.json").write_text('{"default":2}', encoding="utf-8")
    (root / ".env").write_text(
        "CAS_COMMON_CHEMISTRY_API_KEY=old\nEPA_CTX_API_KEY=xyz\nOTHER=2\n",
        encoding="utf-8",
    )

    restored = restore_backup(out, ids, project_root=root, home=home)
    assert restored.safety_backup is not None and restored.safety_backup.exists()
    assert (root / "chemical_database" / "msds_config.json").read_text(encoding="utf-8") == '{"v":1}'
    assert (root / "chemical_database" / "label_assets" / "a.txt").read_text(encoding="utf-8") == "asset"
    assert (root / "chemical_database" / "label_assets" / "keep.txt").exists()
    assert (root / "keyword_map.json").read_text(encoding="utf-8") == '{"k":1}'
    assert (home / ".msds_default.json").read_text(encoding="utf-8") == '{"default":1}'
    env_text = (root / ".env").read_text(encoding="utf-8")
    assert "CAS_COMMON_CHEMISTRY_API_KEY=abc" in env_text
    assert "EPA_CTX_API_KEY=xyz" in env_text
    assert "OTHER=2" in env_text
    assert "CAS_COMMON_CHEMISTRY_API_KEY" in restored.restored_keys


def test_bak_files_excluded_by_default(tmp_path: Path):
    root, home = _setup(tmp_path)
    (root / "chemical_database" / "label_assets" / "a.txt.bak.1").write_text("bak", encoding="utf-8")
    out = tmp_path / "backup.zip"
    create_backup(["database.label_assets"], out, project_root=root, home=home)
    manifest = inspect_backup(out)
    names = [f.path for e in manifest.entries for f in e.files]
    assert "a.txt" in names
    assert "a.txt.bak.1" not in names

    out2 = tmp_path / "backup2.zip"
    create_backup(
        ["database.label_assets"], out2, project_root=root, home=home, include_bak=True
    )
    names2 = [f.path for e in inspect_backup(out2).entries for f in e.files]
    assert "a.txt.bak.1" in names2


def test_restore_clean_dirs(tmp_path: Path):
    root, home = _setup(tmp_path)
    out = tmp_path / "backup.zip"
    create_backup(["database.label_assets"], out, project_root=root, home=home)
    (root / "chemical_database" / "label_assets" / "extra.txt").write_text("extra", encoding="utf-8")
    restore_backup(
        out,
        ["database.label_assets"],
        project_root=root,
        home=home,
        clean_dirs=True,
        safety_backup=False,
    )
    assert not (root / "chemical_database" / "label_assets" / "extra.txt").exists()
    assert (root / "chemical_database" / "label_assets" / "a.txt").exists()


def test_password_protected_backup(tmp_path: Path):
    pytest.importorskip("pyzipper")
    root, home = _setup(tmp_path)
    out = tmp_path / "enc.zip"
    ids = ["database.msds", api_selection_id("CAS_COMMON_CHEMISTRY_API_KEY")]
    result = create_backup(ids, out, project_root=root, home=home, password="secret")
    assert result.encrypted
    with pytest.raises(BackupPasswordRequired):
        inspect_backup(out)
    manifest = inspect_backup(out, password="secret")
    assert manifest.encrypted
    (root / "chemical_database" / "msds_config.json").write_text('{"v":2}', encoding="utf-8")
    restore_backup(out, ids, project_root=root, home=home, password="secret")
    assert (root / "chemical_database" / "msds_config.json").read_text(encoding="utf-8") == '{"v":1}'


def test_restore_api_key_missing_in_current_env(tmp_path: Path):
    root, home = _setup(tmp_path)
    out = tmp_path / "api.zip"
    create_backup(
        [api_selection_id("CAS_COMMON_CHEMISTRY_API_KEY")],
        out,
        project_root=root,
        home=home,
    )
    (root / ".env").write_text("OTHER=2\n", encoding="utf-8")
    restore_backup(
        out,
        [api_selection_id("CAS_COMMON_CHEMISTRY_API_KEY")],
        project_root=root,
        home=home,
        safety_backup=False,
    )
    text = (root / ".env").read_text(encoding="utf-8")
    assert "CAS_COMMON_CHEMISTRY_API_KEY=abc" in text
    assert "OTHER=2" in text


def test_restore_failure_rolls_back(monkeypatch, tmp_path: Path):
    root, home = _setup(tmp_path)
    out = tmp_path / "backup.zip"
    ids = ["database.msds", api_selection_id("CAS_COMMON_CHEMISTRY_API_KEY")]
    create_backup(ids, out, project_root=root, home=home)
    (root / "chemical_database" / "msds_config.json").write_text('{"v":2}', encoding="utf-8")
    (root / ".env").write_text(
        "CAS_COMMON_CHEMISTRY_API_KEY=old\nOTHER=2\n", encoding="utf-8"
    )

    import src.backup_service as service

    def boom(*_args, **_kwargs):
        raise RuntimeError("simulated failure")

    monkeypatch.setattr(service, "_merge_env", boom)
    with pytest.raises(BackupError):
        restore_backup(out, ids, project_root=root, home=home)
    # 文件从安全备份回滚；.env 从内存快照回滚
    assert (root / "chemical_database" / "msds_config.json").read_text(encoding="utf-8") == '{"v":2}'
    assert (root / ".env").read_text(encoding="utf-8") == "CAS_COMMON_CHEMISTRY_API_KEY=old\nOTHER=2\n"


def test_backup_output_inside_source_rejected(tmp_path: Path):
    root, home = _setup(tmp_path)
    out = root / "chemical_database" / "label_assets" / "backup.zip"
    with pytest.raises(BackupError):
        create_backup(["database.label_assets"], out, project_root=root, home=home)


def test_restore_rejects_path_traversal(tmp_path: Path):
    root, home = _setup(tmp_path)
    out = tmp_path / "evil.zip"
    manifest = {
        "format": "msds-backup",
        "manifest_version": 1,
        "created_at": "2026-01-01T00:00:00",
        "items": [
            {
                "id": "database.msds",
                "category": "database",
                "label": "msds",
                "kind": "file",
                "root": "project",
                "relative_path": "chemical_database/msds_config.json",
                "sensitive": False,
                "keys": [],
                "archive_prefix": "payload/database.msds",
                "files": [
                    {"path": "../evil.txt", "size": 4, "sha256": "0" * 64}
                ],
            }
        ],
    }
    with zipfile.ZipFile(out, "w") as zf:
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False))
        zf.writestr("payload/database.msds/../evil.txt", b"evil")
    with pytest.raises(BackupError):
        restore_backup(
            out,
            ["database.msds"],
            project_root=root,
            home=home,
            safety_backup=False,
        )


def test_restore_rejects_hash_mismatch(tmp_path: Path):
    root, home = _setup(tmp_path)
    out = tmp_path / "badhash.zip"
    manifest = {
        "format": "msds-backup",
        "manifest_version": 1,
        "created_at": "2026-01-01T00:00:00",
        "items": [
            {
                "id": "database.msds",
                "category": "database",
                "label": "msds",
                "kind": "file",
                "root": "project",
                "relative_path": "chemical_database/msds_config.json",
                "sensitive": False,
                "keys": [],
                "archive_prefix": "payload/database.msds",
                "files": [
                    {"path": "msds_config.json", "size": 4, "sha256": "0" * 64}
                ],
            }
        ],
    }
    with zipfile.ZipFile(out, "w") as zf:
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False))
        zf.writestr("payload/database.msds/msds_config.json", b"evil")
    with pytest.raises(BackupError):
        restore_backup(
            out,
            ["database.msds"],
            project_root=root,
            home=home,
            safety_backup=False,
        )
