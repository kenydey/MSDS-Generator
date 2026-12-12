# -*- coding: utf-8 -*-
"""依赖管理和自动安装"""

import importlib.util
import subprocess
import sys
from importlib.metadata import PackageNotFoundError, version
from typing import List, Tuple, Dict

# 缓存已检查的包状态，避免重复检查
_PACKAGE_CACHE: Dict[str, bool] = {}

# PyPI 分发名与 Python 导入模块名不一致时的映射
IMPORT_NAME_OVERRIDES: Dict[str, str] = {
    "python-docx": "docx",
    "PyMuPDF": "fitz",
    "python-dotenv": "dotenv",
    "Pillow": "PIL",
    "pyyaml": "yaml",
    "pdfminer.six": "pdfminer",
    "jsonpath-ng": "jsonpath_ng",
    "ChemSpiPy": "chemspipy",
    "ctx-python": "ctx",
}


# 所有必需的依赖包（与 requirements.txt 对齐）
REQUIRED_PACKAGES = [
    # 文件解析依赖
    "python-docx>=0.8.11",
    "pdfplumber>=0.10.0",
    "PyPDF2>=3.0.0",
    "chardet>=5.2.0",
    # 数据处理
    "pandas>=2.0.0",
    "openpyxl>=3.1.0",
    "numpy>=1.24.0",
    # GHS MSDS PDF 生成依赖
    "chemicals>=0.1.0",
    "thermo>=0.2.0",
    "jinja2>=3.1.0",
    "reportlab>=3.6.0",
    # PySide6 GUI
    "PySide6>=6.5.0",
    # API 密钥与 .env
    "python-dotenv>=1.0.0",
    # EPA 毒理/生态数据
    "ctx-python>=0.1.0",
    # 本地优先级联检索与 ECHA 校验
    "requests>=2.31.0",
    "tenacity>=8.2.0",
    "pydantic>=2.4.0",
]

# 可选依赖（如果安装失败不影响程序运行）
OPTIONAL_PACKAGES = [
    "ChemSpiPy>=2.0.0",
    # 备份密码保护
    "pyzipper>=0.3.6",
    # JSON MSDS 解析增强
    "jsonpath-ng>=1.6.0",
    "jmespath>=1.0.0",
    "pyyaml>=6.0",
    "cerberus>=1.3.5",
    # Word MSDS 解析多引擎
    "docx2txt>=0.8",
    "mammoth>=1.6.0",
    "pypandoc>=1.12",
    # SDS Parser 多引擎与 OCR
    "PyMuPDF>=1.23.0",
    "pdfminer.six>=20221105",
    "pytesseract>=0.3.10",
    "Pillow>=10.0.0",
]


def _extract_base_name(package_name: str) -> str:
    return package_name.split(">=")[0].split("==")[0].split("<")[0].strip()


def _normalize_dist_name(name: str) -> str:
    return name.lower().replace("_", "-")


def _is_installed_via_metadata(dist_name: str) -> bool:
    """按 PyPI 分发包名检测（与 pip install 一致）。"""
    candidates = {dist_name, _normalize_dist_name(dist_name)}
    for candidate in candidates:
        try:
            version(candidate)
            return True
        except PackageNotFoundError:
            continue
    return False


def _is_importable(module_name: str) -> bool:
    try:
        return importlib.util.find_spec(module_name) is not None
    except (ImportError, ModuleNotFoundError, ValueError):
        return False


def _is_installed_via_import(dist_name: str) -> bool:
    """metadata 查不到时，按已知导入名或启发式规则 fallback。"""
    import_names = []
    override = IMPORT_NAME_OVERRIDES.get(dist_name)
    if override:
        import_names.append(override)
    import_names.append(dist_name.replace("-", "_"))
    import_names.append(_normalize_dist_name(dist_name).replace("-", "_"))
    for import_name in import_names:
        if import_name and _is_importable(import_name):
            return True
    return False


def _is_installed_via_pip_show(dist_name: str) -> bool:
    """末位 fallback：用当前解释器的 pip show 确认。"""
    # 打包运行时 sys.executable 是 MSDSGenerator.exe，调用 pip 会重新启动
    # 整个 GUI，造成无限多开；冻结环境只依赖 metadata/import 检测。
    if getattr(sys, "frozen", False):
        return False
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "show", dist_name],
            capture_output=True,
            text=True,
            timeout=30,
        )
        return result.returncode == 0
    except (subprocess.TimeoutExpired, OSError):
        return False


def check_package_installed(package_name: str, use_cache: bool = True) -> bool:
    """
    检查包是否已安装（带缓存优化）

    优先使用 importlib.metadata 按分发包名检测；必要时 fallback 导入名或 pip show。

    :param package_name: 包名（可包含版本号）
    :param use_cache: 是否使用缓存（默认True，加快重复检查速度）
    :return: 是否已安装
    """
    base_name = _extract_base_name(package_name)

    if use_cache and base_name in _PACKAGE_CACHE:
        return _PACKAGE_CACHE[base_name]

    if _is_installed_via_metadata(base_name):
        result = True
    elif _is_installed_via_import(base_name):
        result = True
    else:
        result = _is_installed_via_pip_show(base_name)

    if use_cache:
        _PACKAGE_CACHE[base_name] = result

    return result


def clear_package_cache():
    """清除包检查缓存（用于重新检查）"""
    global _PACKAGE_CACHE
    _PACKAGE_CACHE.clear()


def invalidate_package_cache(package_name: str) -> None:
    """清除单个包的缓存条目（安装/卸载后调用）。"""
    base_name = _extract_base_name(package_name)
    _PACKAGE_CACHE.pop(base_name, None)


def install_package(package: str, progress_callback=None) -> Tuple[bool, str]:
    """安装单个包"""
    if getattr(sys, "frozen", False):
        msg = "当前为打包安装版，不支持运行时 pip 安装。请重新安装完整版本。"
        if progress_callback:
            progress_callback(msg)
        return False, msg
    try:
        if progress_callback:
            progress_callback(f"正在安装 {package}...")
        else:
            print(f"正在安装 {package}...")
        
        result = subprocess.run(
            [sys.executable, "-m", "pip", "install", package, "--quiet"],
            capture_output=True,
            text=True,
            timeout=300,  # 5分钟超时
        )
        if result.returncode == 0:
            invalidate_package_cache(package)
            _PACKAGE_CACHE[_extract_base_name(package)] = True
            if progress_callback:
                progress_callback(f"✓ {package} 安装成功")
            else:
                print(f"✓ {package} 安装成功")
            return True, ""
        else:
            error_msg = result.stderr or result.stdout
            if progress_callback:
                progress_callback(f"✗ {package} 安装失败: {error_msg[:200]}")
            else:
                print(f"✗ {package} 安装失败: {error_msg[:200]}")
            return False, error_msg
    except subprocess.TimeoutExpired:
        return False, "安装超时"
    except Exception as e:
        return False, str(e)


def check_and_install_dependencies(auto_install: bool = True, progress_callback=None) -> Tuple[bool, List[str]]:
    """
    检查并安装缺失的依赖
    
    :param auto_install: 是否自动安装缺失的依赖
    :param progress_callback: 进度回调函数，接收字符串消息
    :return: (是否全部安装成功, 缺失的包列表)
    """
    missing_packages = []
    
    log = progress_callback if progress_callback else print
    
    def log_msg(msg: str, end: str = "\n"):
        if progress_callback:
            progress_callback(msg + end)
        else:
            print(msg, end=end)
    
    log_msg("=" * 60)
    log_msg("检查依赖包...")
    log_msg("=" * 60)
    
    # 检查必需依赖
    for package in REQUIRED_PACKAGES:
        base_name = package.split(">=")[0].split("==")[0].split("<")[0].strip()
        if not check_package_installed(package):
            missing_packages.append(package)
            log_msg(f"✗ {base_name} 未安装")
        else:
            log_msg(f"✓ {base_name} 已安装")
    
    if not missing_packages:
        log_msg("\n所有依赖已安装！")
        return True, []
    
    log_msg(f"\n发现 {len(missing_packages)} 个缺失的依赖包")
    
    if not auto_install:
        return False, missing_packages

    if getattr(sys, "frozen", False):
        log_msg("\n当前为打包安装版，不支持自动安装依赖。")
        log_msg("请重新安装完整版本，或联系管理员补充运行库。")
        return False, missing_packages

    # 自动安装缺失的依赖
    log_msg("\n开始自动安装缺失的依赖...")
    log_msg("=" * 60)
    
    failed_packages = []
    for i, package in enumerate(missing_packages, 1):
        log_msg(f"[{i}/{len(missing_packages)}] ", end="")
        success, error = install_package(package, progress_callback)
        if not success:
            failed_packages.append((package, error))
    
    log_msg("=" * 60)
    
    if failed_packages:
        log_msg(f"\n警告：{len(failed_packages)} 个包安装失败：")
        for pkg, err in failed_packages:
            log_msg(f"  - {pkg}: {err[:100]}")
        log_msg("\n请手动运行以下命令安装：")
        log_msg(f"pip install {' '.join([pkg.split('>=')[0] for pkg, _ in failed_packages])}")
        return False, [pkg for pkg, _ in failed_packages]
    else:
        log_msg("\n所有依赖安装成功！")
        return True, []


def install_all_dependencies() -> bool:
    """安装所有依赖（用于首次安装）"""
    print("=" * 60)
    print("MSDS 表单生成工具 - 依赖安装")
    print("=" * 60)
    print("\n正在安装所有必需的依赖包...")
    print("这可能需要几分钟时间，请耐心等待...\n")
    
    success, failed = check_and_install_dependencies(auto_install=True)
    
    if success:
        print("\n" + "=" * 60)
        print("✓ 所有依赖安装完成！程序可以正常使用。")
        print("=" * 60)
        return True
    else:
        print("\n" + "=" * 60)
        print("⚠ 部分依赖安装失败，但程序仍可运行。")
        print("某些功能可能不可用。")
        print("=" * 60)
        return False
