# -*- coding: utf-8 -*-
"""系统健康检查：依赖、API、数据库文件、模板完整性。"""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

StatusLevel = Literal["ok", "warn", "error"]

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_DB_FOLDER = _PROJECT_ROOT / "chemical_database"

_CORE_PACKAGE_SPECS = {
    "PySide6": "PySide6>=6.5.0",
    "reportlab": "reportlab>=3.6.0",
    "docx": "python-docx>=0.8.11",
    "pdfplumber": "pdfplumber>=0.10.0",
    "pandas": "pandas>=2.0.0",
    "requests": "requests>=2.31.0",
    "dotenv": "python-dotenv>=1.0.0",
}

_OPTIONAL_PACKAGE_SPECS = [
    ("camelot", "camelot"),
    ("PyMuPDF", "PyMuPDF>=1.23.0"),
    ("NodeGraphQt", "NodeGraphQt"),
    ("pytesseract", "pytesseract>=0.3.10"),
]

_KEY_JSON_FILES = [
    "msds_config.json",
    "tds_config.json",
    "formula_config.json",
    "product_archive.json",
    "company_config.json",
    "hazard_chemical_info.json",
]


@dataclass
class HealthCheckItem:
    id: str
    name: str
    status: StatusLevel
    message: str
    fix_hint: str = ""


@dataclass
class HealthCheckReport:
    items: List[HealthCheckItem] = field(default_factory=list)
    summary: Dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "items": [asdict(i) for i in self.items],
            "summary": self.summary,
        }


def _check_python_version() -> HealthCheckItem:
    v = sys.version_info
    ver = f"{v.major}.{v.minor}.{v.micro}"
    if v.major == 3 and v.minor >= 10:
        return HealthCheckItem("python", "Python 版本", "ok", f"Python {ver}")
    return HealthCheckItem(
        "python", "Python 版本", "warn", f"Python {ver}",
        "建议使用 Python 3.10 及以上版本",
    )


def _module_installed(module_name: str) -> bool:
    return importlib.util.find_spec(module_name) is not None


def _check_packages() -> List[HealthCheckItem]:
    items: List[HealthCheckItem] = []
    try:
        from src.dependency_manager import check_package_installed
    except ImportError:
        check_package_installed = None

    for label, spec in _CORE_PACKAGE_SPECS.items():
        installed = False
        if check_package_installed:
            installed = check_package_installed(spec, use_cache=False)
        else:
            mod = "docx" if label == "docx" else ("dotenv" if label == "dotenv" else label)
            installed = _module_installed(mod)
        pip_name = spec.split(">=")[0]
        if installed:
            items.append(HealthCheckItem(f"pkg_{label}", f"核心包 {label}", "ok", "已安装"))
        else:
            items.append(HealthCheckItem(
                f"pkg_{label}", f"核心包 {label}", "error", "未安装",
                f"pip install {pip_name}",
            ))

    # Ghostscript 可执行文件检测
    found = shutil.which("gswin64c") or shutil.which("gs") or shutil.which("gswin32c")
    if found:
        items.append(HealthCheckItem("opt_ghostscript", "Ghostscript", "ok", found))
    else:
        items.append(HealthCheckItem(
            "opt_ghostscript", "Ghostscript", "warn", "未检测到可执行文件",
            "PDF 表格提取可能降级；可安装 Ghostscript 并加入 PATH",
        ))

    for label, spec in _OPTIONAL_PACKAGE_SPECS:
        installed = False
        if check_package_installed:
            installed = check_package_installed(spec, use_cache=False)
        else:
            mod = "fitz" if label == "PyMuPDF" else label
            installed = _module_installed(mod)
        pip_name = spec.split(">=")[0]
        if installed:
            items.append(HealthCheckItem(f"opt_{label}", f"可选包 {label}", "ok", "已安装"))
        else:
            items.append(HealthCheckItem(
                f"opt_{label}", f"可选包 {label}", "warn", "未安装",
                f"部分功能将降级；可选 pip install {pip_name}",
            ))
    return items


def _check_api_keys() -> List[HealthCheckItem]:
    items: List[HealthCheckItem] = []
    try:
        from src.api_keys import get_cas_api_key, get_ctx_api_key, get_env_path, is_offline_mode
        offline = is_offline_mode()
        if offline:
            items.append(HealthCheckItem(
                "offline_mode", "离线模式", "warn", "MSDS_OFFLINE_MODE 已启用",
                "在线检索已关闭，仅使用本地名录与缓存",
            ))
        cas = get_cas_api_key()
        ctx = get_ctx_api_key()
        env_path = get_env_path()
        if env_path.exists():
            items.append(HealthCheckItem("env_file", ".env 配置文件", "ok", str(env_path)))
        else:
            items.append(HealthCheckItem(
                "env_file", ".env 配置文件", "warn", "不存在",
                "可在 工具→API管理 中配置密钥",
            ))
        if cas:
            items.append(HealthCheckItem("cas_api", "CAS API 密钥", "ok", "已配置"))
        elif not offline:
            items.append(HealthCheckItem(
                "cas_api", "CAS API 密钥", "warn", "未配置",
                "在 .env 中设置 CAS_COMMON_CHEMISTRY_API_KEY",
            ))
        if ctx:
            items.append(HealthCheckItem("ctx_api", "EPA CTX API 密钥", "ok", "已配置"))
        elif not offline:
            items.append(HealthCheckItem(
                "ctx_api", "EPA CTX API 密钥", "warn", "未配置",
                "在 .env 中设置 EPA_CTX_API_KEY",
            ))
    except ImportError:
        items.append(HealthCheckItem(
            "api_keys", "API 密钥模块", "error", "无法加载 api_keys",
            "检查 src/api_keys.py",
        ))
    return items


def _check_database_files(db_folder: Optional[Path] = None) -> List[HealthCheckItem]:
    folder = Path(db_folder) if db_folder else _DB_FOLDER
    items: List[HealthCheckItem] = []
    if not folder.exists():
        items.append(HealthCheckItem(
            "db_folder", "数据库目录", "error", f"不存在: {folder}",
            "创建 chemical_database 目录或检查安装路径",
        ))
        return items
    items.append(HealthCheckItem("db_folder", "数据库目录", "ok", str(folder)))
    for name in _KEY_JSON_FILES:
        path = folder / name
        if not path.exists():
            items.append(HealthCheckItem(
                f"json_{name}", name, "warn", "文件不存在",
                "首次保存或导入时会自动创建",
            ))
            continue
        try:
            with open(path, "r", encoding="utf-8") as f:
                json.load(f)
            size_kb = path.stat().st_size / 1024
            items.append(HealthCheckItem(
                f"json_{name}", name, "ok", f"可读 ({size_kb:.1f} KB)",
            ))
        except json.JSONDecodeError as e:
            items.append(HealthCheckItem(
                f"json_{name}", name, "error", f"JSON 损坏: {e}",
                "尝试从 .bak 备份恢复或联系管理员",
            ))
        except OSError as e:
            items.append(HealthCheckItem(
                f"json_{name}", name, "error", f"无法读取: {e}",
            ))
    cache = folder / "retrieval_cache.json"
    if cache.exists():
        try:
            size_mb = cache.stat().st_size / (1024 * 1024)
            items.append(HealthCheckItem(
                "retrieval_cache", "检索缓存", "ok" if size_mb < 50 else "warn",
                f"{size_mb:.2f} MB",
                "可在检索缓存管理中清理" if size_mb >= 50 else "",
            ))
        except OSError:
            pass
    return items


def _check_templates(db_folder: Optional[Path] = None) -> List[HealthCheckItem]:
    folder = Path(db_folder) if db_folder else _DB_FOLDER
    items: List[HealthCheckItem] = []
    # GHS 标签模板位于项目根目录，与 label_designer/template_manager 一致
    ghs = _PROJECT_ROOT / "ghs_templates"
    if ghs.is_dir():
        index = ghs / "index.json"
        if index.exists():
            items.append(HealthCheckItem("ghs_templates", "GHS 标签模板", "ok", str(ghs)))
        else:
            items.append(HealthCheckItem(
                "ghs_templates", "GHS 标签模板", "warn", "目录存在但缺少 index.json",
            ))
    else:
        items.append(HealthCheckItem(
            "ghs_templates", "GHS 标签模板", "warn", "目录不存在",
            "标签设计器可能无法加载模板",
        ))
    tpl = folder / "templates"
    if tpl.is_dir():
        items.append(HealthCheckItem("export_templates", "导出文件模板", "ok", str(tpl)))
    else:
        items.append(HealthCheckItem(
            "export_templates", "导出文件模板", "warn", "目录不存在",
            "可在 工具→文件模板管理 中创建",
        ))
    return items


def run_health_check(db_folder: Optional[Path] = None) -> HealthCheckReport:
    """运行全部健康检查项，返回报告。"""
    items: List[HealthCheckItem] = []
    items.append(_check_python_version())
    items.extend(_check_packages())
    items.extend(_check_api_keys())
    items.extend(_check_database_files(db_folder))
    items.extend(_check_templates(db_folder))
    summary = {"ok": 0, "warn": 0, "error": 0}
    for it in items:
        summary[it.status] = summary.get(it.status, 0) + 1
    return HealthCheckReport(items=items, summary=summary)


def format_report_text(report: HealthCheckReport) -> str:
    lines = ["=== MSDS 系统诊断报告 ===", ""]
    for it in report.items:
        icon = {"ok": "[OK]", "warn": "[WARN]", "error": "[ERR]"}[it.status]
        lines.append(f"{icon} {it.name}: {it.message}")
        if it.fix_hint:
            lines.append(f"    建议: {it.fix_hint}")
    lines.append("")
    lines.append(
        f"合计: OK={report.summary.get('ok', 0)} "
        f"WARN={report.summary.get('warn', 0)} "
        f"ERROR={report.summary.get('error', 0)}"
    )
    return "\n".join(lines)


def has_errors(report: HealthCheckReport) -> bool:
    return report.summary.get("error", 0) > 0


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="MSDS 系统健康检查")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args()
    rep = run_health_check()
    if args.json:
        print(json.dumps(rep.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(format_report_text(rep))
