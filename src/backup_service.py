# -*- coding: utf-8 -*-
"""备份与还原服务：ZIP 打包、清单校验、安全备份、目录合并和 API Key 合并。"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from src.backup_catalog import (
    API_ITEM_ID,
    BackupItem,
    api_selection_id,
    build_catalog,
    get_item,
    iter_source_files,
    normalize_home,
    normalize_root,
    parse_api_selection_id,
    read_env_entries,
)

try:  # 密码保护为可选依赖
    import pyzipper  # type: ignore
except ImportError:  # pragma: no cover - 取决于运行环境
    pyzipper = None

MANIFEST_NAME = "manifest.json"
MANIFEST_FORMAT = "msds-backup"
MANIFEST_VERSION = 1
ProgressCallback = Optional[Callable[[int, int, str], None]]
CancelCallback = Optional[Callable[[], bool]]


class BackupError(Exception):
    """备份/还原失败。"""


class BackupCancelled(BackupError):
    """用户取消。"""


class BackupPasswordRequired(BackupError):
    """备份已加密，需要密码。"""


@dataclass
class BackupFile:
    path: str
    size: int
    sha256: str

    def as_dict(self) -> Dict[str, Any]:
        return {"path": self.path, "size": self.size, "sha256": self.sha256}


@dataclass
class BackupEntry:
    id: str
    category: str
    label: str
    kind: str
    root: str
    relative_path: str
    sensitive: bool
    keys: List[str] = field(default_factory=list)
    files: List[BackupFile] = field(default_factory=list)
    archive_prefix: str = ""

    @property
    def size(self) -> int:
        return sum(f.size for f in self.files)

    @property
    def file_count(self) -> int:
        return len(self.files)

    @property
    def key_count(self) -> int:
        return len(self.keys)


@dataclass
class BackupManifest:
    path: Path
    created_at: str
    encrypted: bool
    entries: List[BackupEntry]
    manifest_version: int = MANIFEST_VERSION

    @property
    def total_size(self) -> int:
        return sum(e.size for e in self.entries)

    @property
    def total_files(self) -> int:
        return sum(e.file_count for e in self.entries)


@dataclass
class BackupResult:
    path: Path
    item_count: int
    file_count: int
    total_size: int
    encrypted: bool
    warnings: List[str] = field(default_factory=list)


@dataclass
class RestoreResult:
    restored_ids: List[str]
    restored_keys: List[str] = field(default_factory=list)
    safety_backup: Optional[Path] = None
    warnings: List[str] = field(default_factory=list)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _valid_sha256(value: str) -> bool:
    text = (value or "").strip().lower()
    return len(text) == 64 and all(c in "0123456789abcdef" for c in text)


def _valid_env_key(key: str) -> bool:
    if not key or not (key[0].isalpha() or key[0] == "_"):
        return False
    return all(c.isalnum() or c == "_" for c in key)


def _check_cancel(cancel: CancelCallback) -> None:
    if cancel and cancel():
        raise BackupCancelled("操作已取消")


def _progress(progress: ProgressCallback, done: int, total: int, name: str) -> None:
    if progress:
        progress(done, total, name)


def _is_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def _compression_for(name: str, default: int) -> int:
    ext = Path(name).suffix.lower()
    if ext in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".pdf", ".docx", ".xlsx", ".pptx", ".ttf", ".otf", ".woff", ".woff2", ".zip"}:
        return zipfile.ZIP_STORED
    return default


def _pyzipper_required() -> None:
    if pyzipper is None:
        raise BackupError(
            "密码保护需要安装 pyzipper。请运行：pip install pyzipper"
        )


def _open_zip_write(path: Path, password: Optional[str]):
    if password:
        _pyzipper_required()
        zf = pyzipper.AESZipFile(
            path,
            "w",
            compression=pyzipper.ZIP_DEFLATED,
            encryption=pyzipper.WZ_AES,
            allowZip64=True,
        )
        zf.setpassword(password.encode("utf-8"))
        zf.setencryption(pyzipper.WZ_AES)
        return zf, True
    return (
        zipfile.ZipFile(
            path, "w", compression=zipfile.ZIP_DEFLATED, allowZip64=True
        ),
        False,
    )


def _open_zip_read(path: Path, password: Optional[str]):
    try:
        zf = zipfile.ZipFile(path, "r")
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError) as e:
        if password and pyzipper is not None:
            try:
                zf = pyzipper.AESZipFile(path, "r")
                zf.setpassword(password.encode("utf-8"))
                return zf, True
            except Exception as inner:
                raise BackupError(f"打开备份失败：{inner}") from e
        if isinstance(e, zipfile.BadZipFile):
            raise BackupError(f"不是有效的 ZIP 备份文件：{e}") from e
        raise BackupError(f"打开备份失败：{e}") from e
    encrypted = any(info.flag_bits & 0x1 for info in zf.infolist())
    if not encrypted:
        return zf, False
    zf.close()
    if not password:
        raise BackupPasswordRequired("备份已加密，请输入密码。")
    _pyzipper_required()
    try:
        zf = pyzipper.AESZipFile(path, "r")
        zf.setpassword(password.encode("utf-8"))
    except Exception as e:  # pragma: no cover - 依赖库行为
        raise BackupError(f"打开加密备份失败：{e}") from e
    return zf, True


def _read_member(zf, name: str, password: Optional[str]) -> bytes:
    try:
        return zf.read(name)
    except (RuntimeError, NotImplementedError) as e:
        if password:
            raise BackupError("密码错误，或备份文件已损坏。") from e
        raise BackupPasswordRequired("备份已加密，请输入密码。") from e
    except KeyError as e:
        raise BackupError(f"备份中缺少文件：{name}") from e


def _manifest_items(manifest: Dict[str, Any]) -> List[BackupEntry]:
    entries: List[BackupEntry] = []
    for raw in manifest.get("items") or []:
        if not isinstance(raw, dict):
            continue
        files = []
        for f in raw.get("files") or []:
            if not isinstance(f, dict):
                continue
            try:
                files.append(
                    BackupFile(
                        path=str(f.get("path") or ""),
                        size=int(f.get("size") or 0),
                        sha256=str(f.get("sha256") or ""),
                    )
                )
            except (TypeError, ValueError):
                continue
        entries.append(
            BackupEntry(
                id=str(raw.get("id") or ""),
                category=str(raw.get("category") or ""),
                label=str(raw.get("label") or ""),
                kind=str(raw.get("kind") or ""),
                root=str(raw.get("root") or "project"),
                relative_path=str(raw.get("relative_path") or ""),
                sensitive=bool(raw.get("sensitive")),
                keys=[str(k) for k in (raw.get("keys") or [])],
                files=files,
                archive_prefix=str(raw.get("archive_prefix") or ""),
            )
        )
    return entries


def inspect_backup(
    backup_path: str | Path,
    password: Optional[str] = None,
) -> BackupManifest:
    path = Path(backup_path)
    if not path.is_file():
        raise BackupError(f"备份文件不存在：{path}")
    zf, encrypted = _open_zip_read(path, password)
    try:
        raw = _read_member(zf, MANIFEST_NAME, password)
    finally:
        zf.close()
    try:
        manifest = json.loads(raw.decode("utf-8"))
    except Exception as e:
        raise BackupError(f"备份清单无法解析：{e}") from e
    if not isinstance(manifest, dict) or manifest.get("format") != MANIFEST_FORMAT:
        raise BackupError("不是有效的 MSDS 备份文件（缺少 manifest 或格式不匹配）。")
    try:
        version = int(manifest.get("manifest_version") or 1)
    except (TypeError, ValueError):
        version = 1
    if version > MANIFEST_VERSION:
        raise BackupError(
            f"备份由更高版本创建（manifest v{version}），当前仅支持 v{MANIFEST_VERSION}。"
        )
    return BackupManifest(
        path=path,
        created_at=str(manifest.get("created_at") or ""),
        encrypted=encrypted or bool(manifest.get("encrypted")),
        entries=_manifest_items(manifest),
        manifest_version=version,
    )


def _selected_api_keys(item: BackupItem, selected_ids: Sequence[str]) -> List[str]:
    selected = set(selected_ids)
    if API_ITEM_ID in selected:
        return list(item.keys)
    keys: List[str] = []
    for sid in selected_ids:
        key = parse_api_selection_id(sid)
        if key and key in item.keys and key not in keys:
            keys.append(key)
    return keys


def _selected_api_keys_for_restore(
    entry: BackupEntry, selected_ids: Sequence[str]
) -> List[str]:
    """还原时以备份中的 Key 为准，不要求当前 .env 已经存在该 Key。"""
    selected = set(selected_ids)
    if API_ITEM_ID in selected:
        return list(entry.keys)
    keys: List[str] = []
    for sid in selected_ids:
        key = parse_api_selection_id(sid)
        if key and key in entry.keys and key not in keys:
            keys.append(key)
    return keys


def _env_key(raw_key: str) -> str:
    key = raw_key.strip()
    if key.startswith("export "):
        key = key[len("export "):].strip()
    return key


def _env_values(env_path: Path) -> Dict[str, Tuple[str, str]]:
    """返回 plain_key -> (raw_key, raw_value)。"""
    out: Dict[str, Tuple[str, str]] = {}
    for raw_key, value in read_env_entries(env_path):
        plain = _env_key(raw_key)
        if plain:
            out[plain] = (raw_key, value)
    return out


def _build_env_payload(keys: Sequence[str], values: Dict[str, Tuple[str, str]]) -> str:
    lines: List[str] = []
    for key in keys:
        entry = values.get(key)
        if not entry:
            continue
        raw_key, value = entry
        lines.append(f"{raw_key}={value}")
    return "\n".join(lines) + ("\n" if lines else "")


def create_backup(
    item_ids: Sequence[str],
    output_path: str | Path,
    *,
    project_root: Optional[Path] = None,
    home: Optional[Path] = None,
    include_bak: bool = False,
    password: Optional[str] = None,
    progress: ProgressCallback = None,
    cancel: CancelCallback = None,
) -> BackupResult:
    root = normalize_root(project_root)
    home_dir = normalize_home(home)
    output = Path(output_path).expanduser().resolve()
    if output.suffix.lower() != ".zip":
        output = output.with_suffix(".zip")
    if output.parent and not output.parent.exists():
        output.parent.mkdir(parents=True, exist_ok=True)

    warnings: List[str] = []
    catalog = build_catalog(root, home_dir)
    selected = list(dict.fromkeys(item_ids))
    plan: List[Tuple[BackupItem, List[str], List[Path]]] = []
    for item in catalog:
        if item.kind == "env":
            keys = _selected_api_keys(item, selected)
            if not keys:
                continue
            env_path = item.path(root, home_dir)
            if not env_path.is_file():
                warnings.append("未找到 .env，跳过 API 设置")
                continue
            plan.append((item, keys, [env_path]))
            continue
        if item.id not in selected:
            continue
        path = item.path(root, home_dir)
        if item.kind == "file":
            if not path.is_file() or path.is_symlink():
                warnings.append(f"跳过不存在的数据：{item.label}（{item.relative_path}）")
                continue
            plan.append((item, [], [path]))
        elif item.kind == "dir":
            if not path.is_dir():
                warnings.append(f"跳过不存在的目录：{item.label}（{item.relative_path}）")
                continue
            plan.append(
                (item, [], iter_source_files(item, root, home_dir, include_bak=include_bak))
            )
    if not plan:
        raise BackupError("没有可备份的项目。")

    # 防止备份文件写入被备份目录内部
    for item, _keys, files in plan:
        item_path = item.path(root, home_dir)
        if item.kind == "dir" and _is_relative_to(output, item_path):
            raise BackupError("备份文件不能保存在被备份的目录内部，请选择其他位置。")
        if item.kind == "file" and output == item_path:
            raise BackupError("备份文件不能覆盖被备份的数据文件。")
        if output in files:
            raise BackupError("备份文件不能覆盖被备份的数据文件。")

    total_files = sum(len(files) for _item, _keys, files in plan)
    temp_path = output.with_name(output.name + ".tmp")
    if temp_path.exists():
        temp_path.unlink()
    manifest_items: List[Dict[str, Any]] = []
    written = 0
    zf = None
    encrypted = bool(password)
    try:
        zf, encrypted = _open_zip_write(temp_path, password)
        for item, api_keys, files in plan:
            _check_cancel(cancel)
            entry_files: List[BackupFile] = []
            archive_prefix = f"payload/{item.id}"
            if item.kind == "env":
                env_values = _env_values(item.path(root, home_dir))
                content = _build_env_payload(api_keys, env_values)
                if not content:
                    warnings.append("API 设置中没有可备份的 Key，已跳过")
                    continue
                arcname = f"{archive_prefix}/selected.env"
                data = content.encode("utf-8")
                zf.writestr(arcname, data, compress_type=zipfile.ZIP_DEFLATED)
                entry_files.append(
                    BackupFile(
                        path="selected.env", size=len(data), sha256=_sha256_bytes(data)
                    )
                )
                written += 1
                _progress(progress, written, total_files, item.label)
            elif item.kind == "file":
                source = files[0]
                arcname = f"{archive_prefix}/{source.name}"
                zf.write(
                    source,
                    arcname,
                    compress_type=_compression_for(source.name, zipfile.ZIP_DEFLATED),
                )
                entry_files.append(
                    BackupFile(
                        path=source.name,
                        size=source.stat().st_size,
                        sha256=_sha256_file(source),
                    )
                )
                written += 1
                _progress(progress, written, total_files, item.label)
            else:
                item_root = item.path(root, home_dir)
                for source in files:
                    rel = source.relative_to(item_root).as_posix()
                    arcname = f"{archive_prefix}/{rel}"
                    zf.write(
                        source,
                        arcname,
                        compress_type=_compression_for(rel, zipfile.ZIP_DEFLATED),
                    )
                    entry_files.append(
                        BackupFile(
                            path=rel,
                            size=source.stat().st_size,
                            sha256=_sha256_file(source),
                        )
                    )
                    written += 1
                    _progress(progress, written, total_files, f"{item.label}: {rel}")
            _check_cancel(cancel)
            manifest_items.append(
                {
                    "id": item.id,
                    "category": item.category,
                    "label": item.label,
                    "kind": item.kind,
                    "root": item.root,
                    "relative_path": item.relative_path,
                    "sensitive": item.sensitive,
                    "keys": api_keys,
                    "archive_prefix": archive_prefix,
                    "files": [f.as_dict() for f in entry_files],
                }
            )
        manifest = {
            "format": MANIFEST_FORMAT,
            "manifest_version": MANIFEST_VERSION,
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "encrypted": encrypted,
            "items": manifest_items,
        }
        if not manifest_items:
            raise BackupError("没有可备份的项目。")
        zf.writestr(
            MANIFEST_NAME,
            json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
            compress_type=zipfile.ZIP_DEFLATED,
        )
        _check_cancel(cancel)
        zf.close()
        zf = None
        _check_cancel(cancel)
        os.replace(temp_path, output)
    except BackupCancelled:
        if zf:
            zf.close()
        if temp_path.exists():
            temp_path.unlink()
        raise
    except Exception:
        if zf:
            zf.close()
        if temp_path.exists():
            temp_path.unlink()
        raise

    return BackupResult(
        path=output,
        item_count=len(manifest_items),
        file_count=written,
        total_size=output.stat().st_size,
        encrypted=encrypted,
        warnings=warnings,
    )


def _safe_rel_path(value: str) -> PurePosixPath:
    rel = PurePosixPath(str(value or "").replace("\\", "/"))
    if rel.is_absolute() or any(part in ("..", "") for part in rel.parts):
        raise BackupError(f"备份中的路径不安全：{value!r}")
    return rel


def _parse_env_text(text: str) -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, value = stripped.partition("=")
        key = key.strip()
        if key.startswith("export "):
            key = key[len("export "):].strip()
        if key:
            out.append((key, value))
    return out


def _merge_env(env_path: Path, key_values: Sequence[Tuple[str, str]]) -> None:
    keys = {k for k, _ in key_values}
    lines: List[str] = []
    if env_path.exists():
        try:
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    raw = line.rstrip("\r\n")
                    stripped = raw.strip()
                    if not stripped or stripped.startswith("#") or "=" not in stripped:
                        lines.append(raw)
                        continue
                    key = stripped.split("=", 1)[0].strip()
                    if key.startswith("export "):
                        key = key[len("export "):].strip()
                    if key in keys:
                        continue
                    lines.append(raw)
        except Exception:
            lines = []
    for key, value in key_values:
        lines.append(f"{key}={value}")
    env_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = env_path.with_name(env_path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + ("\n" if lines else ""))
    os.replace(tmp, env_path)
    try:
        os.chmod(env_path, 0o600)
    except Exception:
        pass
    for key, value in key_values:
        os.environ[key] = value
    try:
        from dotenv import load_dotenv

        load_dotenv(env_path, override=True)
    except ImportError:
        pass


def _clean_dir(target: Path, expected: set[str]) -> None:
    if not target.is_dir():
        return
    for child in sorted(target.rglob("*"), key=lambda p: len(p.parts), reverse=True):
        if not child.is_file():
            continue
        rel = child.relative_to(target).as_posix()
        if rel not in expected:
            try:
                child.unlink()
            except OSError:
                pass
    for child in sorted(target.rglob("*"), key=lambda p: len(p.parts), reverse=True):
        if child.is_dir():
            try:
                child.rmdir()
            except OSError:
                pass


def _default_safety_dir(root: Path) -> Path:
    candidate = root / "backups"
    try:
        candidate.mkdir(parents=True, exist_ok=True)
        test = candidate / ".write_test"
        test.write_text("", encoding="utf-8")
        test.unlink()
        return candidate
    except Exception:
        fallback = Path.home() / "MSDS备份" / "_restore_safety"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


def restore_backup(
    backup_path: str | Path,
    selected_ids: Sequence[str],
    *,
    project_root: Optional[Path] = None,
    home: Optional[Path] = None,
    password: Optional[str] = None,
    clean_dirs: bool = False,
    safety_backup: bool = True,
    backup_dir: Optional[Path] = None,
    progress: ProgressCallback = None,
    cancel: CancelCallback = None,
) -> RestoreResult:
    root = normalize_root(project_root)
    home_dir = normalize_home(home)
    manifest = inspect_backup(backup_path, password=password)
    catalog = build_catalog(root, home_dir)
    selected = list(dict.fromkeys(selected_ids))
    warnings: List[str] = []

    selected_entries: List[Tuple[BackupEntry, BackupItem, List[str]]] = []
    for entry in manifest.entries:
        item = get_item(catalog, entry.id)
        if item is None:
            warnings.append(f"跳过当前版本不支持的备份项：{entry.label or entry.id}")
            continue
        if entry.kind != item.kind:
            warnings.append(f"跳过类型不匹配的备份项：{entry.label or entry.id}")
            continue
        if entry.id == API_ITEM_ID:
            keys = _selected_api_keys_for_restore(entry, selected)
            keys = [k for k in keys if _valid_env_key(k)]
            if not keys:
                continue
            selected_entries.append((entry, item, keys))
        elif entry.id in selected:
            selected_entries.append((entry, item, []))
    if not selected_entries:
        raise BackupError("没有选择可还原的项目。")

    # 计算解压大小，检查磁盘空间
    total_bytes = sum(e.size for e, _i, _k in selected_entries)
    required_bytes = total_bytes * (2 if safety_backup else 1) + 10 * 1024 * 1024
    for target_root in {root, home_dir}:
        try:
            free = shutil.disk_usage(target_root).free
        except Exception:
            continue
        if free < required_bytes:
            raise BackupError(
                f"磁盘空间不足：需要约 {required_bytes / 1048576:.1f} MB，"
                f"当前可用 {free / 1048576:.1f} MB。"
            )

    # 还原前安全备份：仅备份将要覆盖的项目
    safety_path: Optional[Path] = None
    safety_ids: List[str] = []
    if safety_backup:
        for entry, item, keys in selected_entries:
            if entry.id == API_ITEM_ID:
                safety_ids.extend(api_selection_id(k) for k in keys if k in item.keys)
            elif item.path(root, home_dir).exists():
                safety_ids.append(item.id)
        if safety_ids:
            safety_dir = Path(backup_dir) if backup_dir else _default_safety_dir(root)
            safety_dir.mkdir(parents=True, exist_ok=True)
            safety_path = safety_dir / (
                f"pre_restore_{datetime.now():%Y%m%d_%H%M%S_%f}.zip"
            )
            try:
                create_backup(
                    safety_ids,
                    safety_path,
                    project_root=root,
                    home=home_dir,
                    password=password,
                )
            except Exception as e:
                raise BackupError(f"还原前安全备份失败，已中止：{e}") from e

    temp_dir = Path(tempfile.mkdtemp(prefix="msds_restore_"))
    zf = None
    applied: List[str] = []
    env_target: Optional[Path] = None
    env_snapshot: Optional[bytes] = None
    try:
        # 记录 .env 原始内容，便于失败时精确回滚 API Key
        for entry, item, _keys in selected_entries:
            if entry.id == API_ITEM_ID:
                env_target = item.path(root, home_dir)
                env_snapshot = env_target.read_bytes() if env_target.is_file() else None
                break
        zf, _encrypted = _open_zip_read(manifest.path, password)
        extracted: Dict[str, Path] = {}
        total_files = sum(e.file_count for e, _i, _k in selected_entries)
        done = 0
        # 先解压到临时目录并校验哈希
        for entry, item, keys in selected_entries:
            _check_cancel(cancel)
            expected_prefix = f"payload/{entry.id}"
            prefix = PurePosixPath(entry.archive_prefix or expected_prefix)
            if prefix.as_posix().rstrip("/") != expected_prefix:
                raise BackupError(f"备份中的归档路径不安全：{entry.archive_prefix!r}")
            if entry.kind == "env":
                member = f"{prefix.as_posix()}/selected.env"
                data = _read_member(zf, member, password)
                if entry.files:
                    expected = entry.files[0]
                    if not _valid_sha256(expected.sha256):
                        raise BackupError(f"{entry.label} 缺少有效的校验值。")
                    if expected.sha256 and _sha256_bytes(data) != expected.sha256:
                        raise BackupError(f"{entry.label} 校验失败：内容哈希不一致。")
                item_dir = temp_dir / entry.id
                item_dir.mkdir(parents=True, exist_ok=True)
                (item_dir / "selected.env").write_bytes(data)
                extracted[entry.id] = item_dir
                done += 1
                _progress(progress, done, total_files, entry.label)
                continue
            if entry.kind == "file":
                if not entry.files:
                    raise BackupError(f"{entry.label} 的备份清单缺少文件。")
                expected = entry.files[0]
                rel = _safe_rel_path(expected.path)
                if len(rel.parts) != 1:
                    raise BackupError(f"{entry.label} 的备份文件路径不安全。")
                member = f"{prefix.as_posix()}/{rel.as_posix()}"
                data = _read_member(zf, member, password)
                if not _valid_sha256(expected.sha256):
                    raise BackupError(f"{entry.label} 缺少有效的校验值。")
                if expected.sha256 and _sha256_bytes(data) != expected.sha256:
                    raise BackupError(f"{entry.label} 校验失败：内容哈希不一致。")
                if len(data) != expected.size:
                    raise BackupError(f"{entry.label} 校验失败：文件大小不一致。")
                item_dir = temp_dir / entry.id
                item_dir.mkdir(parents=True, exist_ok=True)
                target = item_dir / rel.name
                target.write_bytes(data)
                extracted[entry.id] = target
                done += 1
                _progress(progress, done, total_files, entry.label)
                continue
            # 目录
            item_dir = temp_dir / entry.id
            item_dir.mkdir(parents=True, exist_ok=True)
            for expected in entry.files:
                rel = _safe_rel_path(expected.path)
                member = f"{prefix.as_posix()}/{rel.as_posix()}"
                data = _read_member(zf, member, password)
                if not _valid_sha256(expected.sha256):
                    raise BackupError(f"{entry.label}/{rel} 缺少有效的校验值。")
                if expected.sha256 and _sha256_bytes(data) != expected.sha256:
                    raise BackupError(f"{entry.label}/{rel} 校验失败：内容哈希不一致。")
                if len(data) != expected.size:
                    raise BackupError(f"{entry.label}/{rel} 校验失败：文件大小不一致。")
                out_path = item_dir / Path(*rel.parts)
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_bytes(data)
                done += 1
                _progress(progress, done, total_files, f"{entry.label}: {rel}")
            extracted[entry.id] = item_dir
        zf.close()
        zf = None

        # 应用
        for entry, item, keys in selected_entries:
            _check_cancel(cancel)
            target = item.path(root, home_dir)
            if entry.kind == "env":
                env_text = (extracted[entry.id] / "selected.env").read_text(encoding="utf-8")
                key_values = _parse_env_text(env_text)
                key_values = [(k, v) for k, v in key_values if k in keys]
                if not key_values:
                    warnings.append(f"{entry.label} 中没有可还原的 Key")
                    continue
                _merge_env(target, key_values)
                applied.append(entry.id)
                continue
            if entry.kind == "file":
                source = extracted[entry.id]
                target.parent.mkdir(parents=True, exist_ok=True)
                tmp = target.with_name(target.name + ".restore_tmp")
                shutil.copy2(source, tmp)
                os.replace(tmp, target)
                applied.append(entry.id)
                continue
            # 目录：默认合并
            source_dir = extracted[entry.id]
            target.mkdir(parents=True, exist_ok=True)
            shutil.copytree(source_dir, target, dirs_exist_ok=True)
            if clean_dirs:
                expected = {f.path for f in entry.files}
                _clean_dir(target, expected)
            applied.append(entry.id)
    except Exception as e:
        if zf:
            zf.close()
        # 精确回滚 .env（即使安全备份中没有该 Key）
        if env_target is not None:
            try:
                if env_snapshot is None:
                    if env_target.exists():
                        env_target.unlink()
                else:
                    env_target.write_bytes(env_snapshot)
                    try:
                        os.chmod(env_target, 0o600)
                    except Exception:
                        pass
            except Exception:
                pass
        # 尝试用安全备份回滚
        if safety_path and safety_path.exists():
            try:
                restore_backup(
                    safety_path,
                    safety_ids,
                    project_root=root,
                    home=home_dir,
                    password=password,
                    clean_dirs=False,
                    safety_backup=False,
                    backup_dir=backup_dir,
                )
            except Exception as rollback_error:
                raise BackupError(
                    f"还原失败：{e}\n自动回滚也失败：{rollback_error}\n"
                    f"安全备份位于：{safety_path}"
                ) from e
            if isinstance(e, BackupCancelled):
                raise
            raise BackupError(
                f"还原失败：{e}\n已从安全备份回滚：{safety_path}"
            ) from e
        if isinstance(e, BackupCancelled):
            raise
        raise BackupError(f"还原失败：{e}") from e
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

    restored_keys: List[str] = []
    for entry, _item, keys in selected_entries:
        if entry.id == API_ITEM_ID:
            restored_keys.extend(keys)
    return RestoreResult(
        restored_ids=applied,
        restored_keys=restored_keys,
        safety_backup=safety_path,
        warnings=warnings,
    )
