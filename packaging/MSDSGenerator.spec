# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec：MSDS Generator onedir 打包。

构建：
    pyinstaller --noconfirm --clean packaging/MSDSGenerator.spec
"""

from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).parent
DIST_NAME = "MSDSGenerator"

# 仅打包参考化学数据库和运行所需资源；用户业务数据库、公司资料、日志、
# 标签图片、API 密钥等不进入安装包。
REFERENCE_DATABASES = [
    "common_chemicals.json",
    "chemical_info.json",
    "hazard_chemical_info.json",
    "hazard_statements.json",
    "precaution_statements.json",
    "oel_eh40.json",
    "oel_gbz2_2019.json",
    "gb12268_2025.json",
    "gb6944_2025.json",
]

datas = [
    (str(ROOT / "assets" / "icons"), "assets/icons"),
    (str(ROOT / "pictograms"), "pictograms"),
    (str(ROOT / "hpstatements"), "hpstatements"),
    (str(ROOT / "ghostscript"), "ghostscript"),
    (str(ROOT / "config" / "ghs_standard_map.json"), "config"),
    (str(ROOT / "keyword_map.json"), "."),
    (str(ROOT / "packaging" / "seed" / ".ghs_default_template"), "."),
    (str(ROOT / "packaging" / "seed" / "ghs_templates" / "index.json"), "ghs_templates"),
]
for name in REFERENCE_DATABASES:
    source = ROOT / "chemical_database" / name
    if source.is_file():
        datas.append((str(source), "chemical_database"))

hiddenimports = []
for package in ("gui_pyside6", "src"):
    hiddenimports += collect_submodules(package)

# 已安装的可选增强依赖，存在时一并收集；不存在则跳过。
for package in (
    "mammoth",
    "pdfminer",
    "yaml",
    "docx",
    "openpyxl",
    "reportlab",
    "svglib",
    "segno",
    "pubchempy",
    "chemspipy",
    "camelot",
    "tungsten",
    "pymupdf4llm",
    "img2table",
    "NodeGraphQt",
):
    try:
        hiddenimports += collect_submodules(package)
    except Exception:
        pass

a = Analysis(
    [str(ROOT / "run_msds_pyside6.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "pytest",
        "IPython",
        "notebook",
        "matplotlib",
        "tkinter",
        "PyQt5",
        "PyQt6",
        "tests",
        "torch",
        "torchvision",
        "torchaudio",
        "torchgen",
        "tensorflow",
        "jax",
        "nvidia",
        "scipy._external.array_api_compat",
        "scipy._external.array_api_extra",
        "onnxruntime",
        "grpc",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=DIST_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(ROOT / "assets" / "icons" / "msds.ico"),
    version=str(ROOT / "packaging" / "version_info.txt"),
    contents_directory=".",
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name=DIST_NAME,
)
