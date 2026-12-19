# -*- coding: utf-8 -*-
"""备份还原的数据清单。

集中定义哪些文件/目录/API Key 可以备份，避免备份功能与各业务模块的路径逻辑重复。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

CATEGORY_ORDER = ("database", "config", "api", "audit")
CATEGORY_LABELS = {
    "database": "数据库",
    "config": "配置文件",
    "api": "API 设置",
    "audit": "审计与缓存",
}
CATEGORY_DESCRIPTIONS = {
    "database": "业务数据库、基础化学数据库、标签图片和附件",
    "config": "关键词映射、GHS 映射、导出模板、GHS 标签模板和用户默认文件",
    "api": "按 .env 中的 Key 逐项备份；备份文件中的密钥为明文，请妥善保管",
    "audit": "操作审计、导入审计、迁移清单和检索缓存；默认不勾选",
}

API_KEY_LABELS: Dict[str, str] = {
    "CAS_COMMON_CHEMISTRY_API_KEY": "CAS Common Chemistry API Key",
    "EPA_CTX_API_KEY": "EPA CTX API Key",
    "CTX_API_KEY": "EPA CTX API Key（旧名称）",
    "MSDS_OFFLINE_MODE": "离线模式（MSDS_OFFLINE_MODE）",
    "MSDS_ALWAYS_ECHA": "强制 ECHA 检索（MSDS_ALWAYS_ECHA）",
    "COMPLIANCE_STRICT": "合规严格模式（COMPLIANCE_STRICT）",
}

API_ITEM_ID = "api.env"

_SKIP_DIR_NAMES = {
    "__pycache__",
    ".git",
    ".svn",
    ".hg",
    "node_modules",
    ".pytest_cache",
}
_SKIP_FILE_NAMES = {".DS_Store", "Thumbs.db"}
_BACKUP_SUFFIX_RE = re.compile(r"\.bak(?:\.\d+)?$|\.tmp$|\.restore_bak", re.IGNORECASE)


@dataclass
class BackupItem:
    id: str
    category: str
    label: str
    kind: str  # file | dir | env
    root: str  # project | home
    relative_path: str
    default_selected: bool = True
    sensitive: bool = False
    note: str = ""
    keys: List[str] = field(default_factory=list)

    def path(self, project_root: Path, home: Path) -> Path:
        base = project_root if self.root == "project" else home
        return (base / self.relative_path).resolve()


@dataclass
class ItemStat:
    exists: bool
    size: int = 0
    file_count: int = 0
    key_count: int = 0


def normalize_root(project_root: Optional[Path] = None) -> Path:
    return Path(project_root) if project_root is not None else Path(__file__).resolve().parent.parent


def normalize_home(home: Optional[Path] = None) -> Path:
    return Path(home) if home is not None else Path.home()


def read_env_entries(env_path: Path) -> List[Tuple[str, str]]:
    """读取 .env 中的 KEY=VALUE（保留原始值，不解析引号）。"""
    entries: List[Tuple[str, str]] = []
    if not env_path.exists():
        return entries
    try:
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                raw = line.rstrip("\r\n")
                stripped = raw.strip()
                if not stripped or stripped.startswith("#"):
                    continue
                prefix = ""
                if stripped.startswith("export "):
                    prefix = "export "
                    stripped = stripped[len("export "):].strip()
                if "=" not in stripped:
                    continue
                key, _, value = stripped.partition("=")
                key = key.strip()
                if not key:
                    continue
                # 保留 export 前缀，便于原样合并
                entries.append((f"{prefix}{key}", value))
    except Exception:
        return []
    return entries


def read_env_keys(env_path: Path) -> List[str]:
    keys: List[str] = []
    seen = set()
    for raw_key, _value in read_env_entries(env_path):
        key = raw_key[len("export "):].strip() if raw_key.startswith("export ") else raw_key
        if key and key not in seen:
            seen.add(key)
            keys.append(key)
    return keys


def api_key_label(key: str) -> str:
    return API_KEY_LABELS.get(key, key)


def api_selection_id(key: str) -> str:
    return f"{API_ITEM_ID}::{key}"


def parse_api_selection_id(selection_id: str) -> Optional[str]:
    prefix = f"{API_ITEM_ID}::"
    if selection_id.startswith(prefix):
        return selection_id[len(prefix):]
    return None


def _add_file(
    items: List[BackupItem],
    *,
    item_id: str,
    category: str,
    label: str,
    relative_path: str,
    default_selected: bool = True,
    note: str = "",
    root: str = "project",
    sensitive: bool = False,
) -> None:
    items.append(
        BackupItem(
            id=item_id,
            category=category,
            label=label,
            kind="file",
            root=root,
            relative_path=relative_path,
            default_selected=default_selected,
            sensitive=sensitive,
            note=note,
        )
    )


def _add_dir(
    items: List[BackupItem],
    *,
    item_id: str,
    category: str,
    label: str,
    relative_path: str,
    default_selected: bool = True,
    note: str = "",
) -> None:
    items.append(
        BackupItem(
            id=item_id,
            category=category,
            label=label,
            kind="dir",
            root="project",
            relative_path=relative_path,
            default_selected=default_selected,
            note=note,
        )
    )


def build_catalog(
    project_root: Optional[Path] = None,
    home: Optional[Path] = None,
) -> List[BackupItem]:
    """构建当前安装的备份项清单。"""
    root = normalize_root(project_root)
    items: List[BackupItem] = []

    # ---------------- 数据库 ----------------
    _add_file(items, item_id="database.msds", category="database",
              label="安全技术说明书数据库", relative_path="chemical_database/msds_config.json")
    _add_file(items, item_id="database.tds", category="database",
              label="产品说明书数据库", relative_path="chemical_database/tds_config.json")
    _add_file(items, item_id="database.formula", category="database",
              label="配方管理数据库", relative_path="chemical_database/formula_config.json")
    _add_file(items, item_id="database.label", category="database",
              label="标签数据库", relative_path="chemical_database/label_config.json")
    _add_file(items, item_id="database.archive", category="database",
              label="产品档案", relative_path="chemical_database/product_archive.json")
    _add_file(items, item_id="database.company", category="database",
              label="公司配置", relative_path="chemical_database/company_config.json")
    _add_file(items, item_id="database.categories", category="database",
              label="公司产品类别配置", relative_path="chemical_database/company_product_categories.json")
    _add_dir(items, item_id="database.label_assets", category="database",
             label="标签图片资源", relative_path="chemical_database/label_assets",
             default_selected=False, note="约 253 MB，默认不勾选；还原标签图片时需要")
    _add_dir(items, item_id="database.msds_files", category="database",
             label="MSDS 附件/导出文件", relative_path="chemical_database/msds_files")
    _add_dir(items, item_id="database.vendor_profiles", category="database",
             label="供应商导入模板", relative_path="chemical_database/vendor_import_profiles")

    _add_file(items, item_id="database.common_chemicals", category="database",
              label="常见化学品 CAS 库", relative_path="chemical_database/common_chemicals.json",
              note="约 27 MB")
    _add_file(items, item_id="database.chemical_info", category="database",
              label="化学品信息表", relative_path="chemical_database/chemical_info.json")
    _add_file(items, item_id="database.hazard_chemical_info", category="database",
              label="危险化学品信息表", relative_path="chemical_database/hazard_chemical_info.json")
    _add_file(items, item_id="database.hazard_statements", category="database",
              label="危险性说明", relative_path="chemical_database/hazard_statements.json")
    _add_file(items, item_id="database.precaution_statements", category="database",
              label="防范说明", relative_path="chemical_database/precaution_statements.json")
    _add_file(items, item_id="database.oel_eh40", category="database",
              label="职业接触限值 EH40", relative_path="chemical_database/oel_eh40.json")
    _add_file(items, item_id="database.oel_gbz", category="database",
              label="职业接触限值 GBZ2.1-2019", relative_path="chemical_database/oel_gbz2_2019.json")
    _add_file(items, item_id="database.gb12268", category="database",
              label="GB12268-2025", relative_path="chemical_database/gb12268_2025.json")
    _add_file(items, item_id="database.gb6944", category="database",
              label="GB6944-2025", relative_path="chemical_database/gb6944_2025.json")
    _add_file(items, item_id="database.oel_osha", category="database",
              label="OSHA Annotated PELs SQLite", relative_path="chemical_database/oel_osha_annotated.sqlite3")
    _add_file(items, item_id="database.oel_crosswalk", category="database",
              label="公开 OEL 交叉数据", relative_path="chemical_database/oel_crosswalk_2026.json")
    _add_file(items, item_id="database.oel_supplied", category="database",
              label="用户 OEL 对照数据", relative_path="chemical_database/oel_supplied_2026.json")
    _add_file(items, item_id="database.acgih", category="database",
              label="ACGIH TLV 2024", relative_path="chemical_database/acgih_2024.json")
    _add_file(items, item_id="database.dnel", category="database",
              label="DNEL 数据（DGUV）", relative_path="chemical_database/dnel_dguv_2026.json")
    _add_file(items, item_id="database.dnel_echa", category="database",
              label="DNEL 数据（ECHA）", relative_path="chemical_database/dnel_echa_2026.json")
    _add_file(items, item_id="database.pnec", category="database",
              label="PNEC 数据", relative_path="chemical_database/pnec_norman_2026.json")
    _add_file(items, item_id="database.jtt617", category="database",
              label="JT/T 617.3 品名表", relative_path="chemical_database/jtt617_3_2018.json")
    _add_file(items, item_id="database.jtt617_sections", category="database",
              label="JT/T 617 分册解析摘要", relative_path="chemical_database/jtt617_sections_2018.json")
    _add_file(items, item_id="database.jtt617_rules", category="database",
              label="JT/T 617 规则表", relative_path="chemical_database/jtt617_rules_2018.json")
    _add_file(items, item_id="database.un_tdg", category="database",
              label="UN 危险货物表", relative_path="chemical_database/un_tdg_2013_zh.json")
    _add_file(items, item_id="database.un_dgl_source", category="database",
              label="UN DGL 源表", relative_path="chemical_database/un_dgl_source.json")
    _add_file(items, item_id="database.adr_table", category="database",
              label="ADR 2025 Table A", relative_path="chemical_database/adr_table_a_2025.json")
    _add_file(items, item_id="database.adr_trilingual", category="database",
              label="ADR 2025 Table A（西/英/中）", relative_path="chemical_database/adr_table_a_2025_trilingual.json")
    _add_file(items, item_id="database.adr_trilingual_xlsx", category="database",
              label="ADR 2025 Table A（西/英/中）Excel", relative_path="chemical_database/adr_table_a_2025_trilingual.xlsx")
    _add_file(items, item_id="database.adr_part2", category="database",
              label="ADR 2025 Part 2 分类规则文本", relative_path="chemical_database/adr_2025_part2.json")
    _add_file(items, item_id="database.adr_criteria", category="database",
              label="ADR 2025 类别阈值", relative_path="chemical_database/adr_2025_class_criteria.json")
    _add_file(items, item_id="database.adr_transport_rules", category="database",
              label="ADR 2025 运输规则表达式", relative_path="chemical_database/adr_2025_transport_rules.json")
    _add_file(items, item_id="database.adr_special_provisions", category="database",
              label="ADR 2025 Chapter 3.3 特殊规定", relative_path="chemical_database/adr_2025_special_provisions.json")
    _add_file(items, item_id="database.adr_infectious", category="database",
              label="ADR 2025 6.2 Category A 病原体示例", relative_path="chemical_database/adr_2025_infectious_pathogens.json")
    _add_file(items, item_id="database.adr_peroxides", category="database",
              label="ADR 2025 5.2 有机过氧化物表", relative_path="chemical_database/adr_2025_organic_peroxides.json")
    _add_file(items, item_id="database.adr_class1_codes", category="database",
              label="ADR 2025 Class 1 分类代码表", relative_path="chemical_database/adr_2025_class1_codes.json")
    _add_file(items, item_id="database.adr_radioactive", category="database",
              label="ADR 2025 Class 7 A1/A2", relative_path="chemical_database/adr_2025_radioactive.json")
    _add_file(items, item_id="database.adr_radionuclides", category="database",
              label="ADR 2025 Class 7 具体核素表", relative_path="chemical_database/adr_2025_radionuclides.json")
    _add_file(items, item_id="database.adr_aquatic", category="database",
              label="ADR 2025 Class 9 M 因子表", relative_path="chemical_database/adr_2025_aquatic_m_factors.json")
    _add_file(items, item_id="database.adr_class1_series", category="database",
              label="ADR 2025 Class 1 试验系列", relative_path="chemical_database/adr_2025_class1_test_series.json")
    _add_file(items, item_id="database.adr_class9_entries", category="database",
              label="ADR 2025 Class 9 杂项条目", relative_path="chemical_database/adr_2025_class9_entries.json")
    _add_file(items, item_id="database.un_manual_class1", category="database",
              label="UN Manual Rev.8 Class 1 试验数据", relative_path="chemical_database/un_manual_class1.json")
    _add_file(items, item_id="database.adr_class8_flow", category="database",
              label="ADR 2025 Class 8 流程图", relative_path="chemical_database/adr_2025_class8_flow.json")
    _add_file(items, item_id="database.adr_class7_package", category="database",
              label="ADR 2025 Class 7 包装分类", relative_path="chemical_database/adr_2025_class7_package.json")
    _add_file(items, item_id="database.adr_class9_table_a", category="database",
              label="ADR 2025 Class 9 Table A", relative_path="chemical_database/adr_2025_class9_table_a.json")
    _add_file(items, item_id="database.adr_class9_index", category="database",
              label="ADR 2025 Class 9 名称/UN 索引", relative_path="chemical_database/adr_2025_class9_index.json")
    _add_file(items, item_id="database.imdg_dgl_2024", category="database",
              label="IMDG 2024 Amendment 42-24 DGL", relative_path="chemical_database/imdg_dgl_2024.json")
    _add_dir(items, item_id="database.transport_modes", category="database",
             label="运输方式规则表", relative_path="chemical_database/transport_modes")
    _add_file(items, item_id="database.dataset_manifest", category="database",
              label="数据版本清单", relative_path="chemical_database/dataset_manifest.json")
    _add_file(items, item_id="database.transport_gap_report", category="database",
              label="运输数据缺口报告", relative_path="chemical_database/transport_gap_report.json")

    # ---------------- 配置文件 ----------------
    _add_file(items, item_id="config.keyword_map", category="config",
              label="关键词映射", relative_path="keyword_map.json")
    _add_file(items, item_id="config.ghs_standard_map", category="config",
              label="GHS 分类映射", relative_path="config/ghs_standard_map.json")
    _add_file(items, item_id="config.ghs_default_template", category="config",
              label="默认 GHS 模板选择", relative_path=".ghs_default_template")
    _add_file(items, item_id="config.tds_default", category="config",
              label="TDS 默认表单", relative_path="chemical_database/tds_default.json")
    _add_dir(items, item_id="config.export_templates", category="config",
             label="导出文件模板", relative_path="chemical_database/templates")
    _add_dir(items, item_id="config.ghs_templates", category="config",
             label="GHS 标签模板", relative_path="ghs_templates", note="约 11 MB")
    _add_file(items, item_id="config.oel_source_priority", category="config",
              label="OEL 来源优先级", relative_path="chemical_database/oel_source_priority.json")
    _add_file(items, item_id="config.user_default", category="config",
              label="用户默认表单", relative_path=".msds_default.json",
              root="home", note="当前用户目录")
    _add_file(items, item_id="config.user_ingredients", category="config",
              label="当前成分表缓存", relative_path=".msds_ingredients.json",
              root="home", note="当前用户目录")
    _add_file(items, item_id="config.last_path", category="config",
              label="最近文件目录", relative_path="config/last_file_path.json",
              default_selected=False, note="保存的是本机路径，跨电脑还原意义不大")
    _add_file(items, item_id="config.last_session", category="config",
              label="上次会话", relative_path="last_session.json",
              default_selected=False, note="本机会话状态，默认不备份")

    # ---------------- API 设置 ----------------
    env_path = root / ".env"
    env_keys = read_env_keys(env_path)
    items.append(
        BackupItem(
            id=API_ITEM_ID,
            category="api",
            label="API 设置（.env）",
            kind="env",
            root="project",
            relative_path=".env",
            default_selected=bool(env_keys),
            sensitive=True,
            note="按 Key 逐项备份；值不会显示在界面上，备份文件中为明文",
            keys=env_keys,
        )
    )

    # ---------------- 审计与缓存 ----------------
    _add_file(items, item_id="audit.operations", category="audit",
              label="操作审计日志", relative_path="chemical_database/audit_log.jsonl",
              default_selected=False, note="将覆盖当前日志")
    _add_file(items, item_id="audit.imports", category="audit",
              label="导入审计日志", relative_path="chemical_database/import_audit_log.jsonl",
              default_selected=False, note="将覆盖当前日志")
    _add_file(items, item_id="audit.migration", category="audit",
              label="迁移人工清单", relative_path="chemical_database/migration_manual.csv",
              default_selected=False)
    _add_file(items, item_id="audit.retrieval_cache", category="audit",
              label="检索缓存", relative_path="chemical_database/retrieval_cache.json",
              default_selected=False, note="可重新生成")

    return items


def get_item(items: Sequence[BackupItem], item_id: str) -> Optional[BackupItem]:
    for item in items:
        if item.id == item_id:
            return item
    return None


def is_excluded_dir(name: str) -> bool:
    return name in _SKIP_DIR_NAMES


def is_excluded_file(name: str, include_bak: bool = False) -> bool:
    if name in _SKIP_FILE_NAMES:
        return True
    if name.endswith(".pyc"):
        return True
    if not include_bak and _BACKUP_SUFFIX_RE.search(name):
        return True
    return False


def iter_source_files(item: BackupItem, root: Path, home: Path, include_bak: bool = False) -> List[Path]:
    """返回 item 下需要打包的文件（已排除 .bak/.tmp/缓存目录）。"""
    path = item.path(root, home)
    if item.kind == "file":
        return [path] if path.is_file() else []
    if item.kind == "dir":
        if not path.is_dir():
            return []
        result: List[Path] = []
        for child in path.rglob("*"):
            if not child.is_file():
                continue
            if child.is_symlink():
                continue
            rel_parts = child.relative_to(path).parts
            if any(is_excluded_dir(part) for part in rel_parts[:-1]):
                continue
            if is_excluded_file(child.name, include_bak=include_bak):
                continue
            result.append(child)
        result.sort(key=lambda p: str(p.relative_to(path)).casefold())
        return result
    return []


def measure_item(
    item: BackupItem,
    root: Path,
    home: Path,
    include_bak: bool = False,
) -> ItemStat:
    path = item.path(root, home)
    if item.kind == "env":
        keys = read_env_keys(path)
        return ItemStat(exists=path.is_file(), size=path.stat().st_size if path.is_file() else 0,
                        file_count=1 if path.is_file() else 0, key_count=len(keys))
    if item.kind == "file":
        if not path.is_file():
            return ItemStat(exists=False)
        return ItemStat(exists=True, size=path.stat().st_size, file_count=1)
    if item.kind == "dir":
        if not path.is_dir():
            return ItemStat(exists=False)
        files = iter_source_files(item, root, home, include_bak=include_bak)
        return ItemStat(exists=True, size=sum(f.stat().st_size for f in files), file_count=len(files))
    return ItemStat(exists=False)


def category_items(items: Sequence[BackupItem], category: str) -> List[BackupItem]:
    return [item for item in items if item.category == category]


def format_size(num_bytes: int) -> str:
    value = float(num_bytes or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            if unit == "B":
                return f"{int(value)} B"
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"
