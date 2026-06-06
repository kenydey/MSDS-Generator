# -*- coding: utf-8 -*-
"""ReportLab 中文字体解析与注册（TDS / MSDS PDF 共用）"""

from __future__ import annotations

import platform
from pathlib import Path
from typing import Any, List, Optional, Tuple

_FONT_PATH_TO_DOCX_NAME = {
    "simsun": "宋体",
    "msyh": "微软雅黑",
    "simhei": "黑体",
}

_PROJECT_ROOT = Path(__file__).resolve().parent.parent

_VALID_FONT_MAGICS = (
    b"\x00\x01\x00\x00",
    b"OTTO",
    b"ttcf",
    b"true",
    b"typ1",
)


def is_valid_font_file(path: Path) -> bool:
    """检查文件头是否为可识别的字体格式。"""
    try:
        if not path.is_file() or path.stat().st_size < 12:
            return False
        with open(path, "rb") as f:
            head = f.read(4)
        return head in _VALID_FONT_MAGICS
    except OSError:
        return False


def _collect_unique_paths(extra: Optional[List[Path]], names: List[str], base: Path) -> List[Path]:
    seen: set[str] = set()
    ordered: List[Path] = []

    def _add(p: Path) -> None:
        if not p.exists():
            return
        key = str(p.resolve())
        if key not in seen:
            seen.add(key)
            ordered.append(p)

    if extra:
        for p in extra:
            _add(p)
    for name in names:
        _add(base / name)
    return ordered


def iter_chinese_font_candidates(extra_candidates: Optional[List[Path]] = None) -> List[Tuple[Path, bool]]:
    """按优先级返回 (path, is_ttc) 列表，仅包含有效字体文件。"""
    ordered = _collect_unique_paths(
        extra_candidates,
        ["SimSun.ttf", "simsun.ttf", "simsun.ttc", "msyh.ttc", "simsunb.ttf"],
        _PROJECT_ROOT / "fonts",
    )
    if platform.system() == "Windows":
        ordered.extend(
            _collect_unique_paths(
                None,
                ["simsun.ttc", "simsun.ttf", "msyh.ttc", "msyhbd.ttc", "simhei.ttf"],
                Path("C:/Windows/Fonts"),
            )
        )
    seen: set[str] = set()
    result: List[Tuple[Path, bool]] = []
    for p in ordered:
        key = str(p.resolve())
        if key in seen:
            continue
        seen.add(key)
        if is_valid_font_file(p):
            result.append((p, p.suffix.lower() == ".ttc"))
    return result


def iter_bold_font_candidates() -> List[Tuple[Path, bool]]:
    """粗体字体候选（独立文件优先）。"""
    ordered = _collect_unique_paths(
        None,
        ["simsunb.ttf"],
        _PROJECT_ROOT / "fonts",
    )
    if platform.system() == "Windows":
        ordered.extend(
            _collect_unique_paths(
                None,
                ["msyhbd.ttc", "simhei.ttf", "simsunb.ttf"],
                Path("C:/Windows/Fonts"),
            )
        )
    seen: set[str] = set()
    result: List[Tuple[Path, bool]] = []
    for p in ordered:
        key = str(p.resolve())
        if key in seen:
            continue
        seen.add(key)
        if is_valid_font_file(p):
            result.append((p, p.suffix.lower() == ".ttc"))
    return result


def resolve_chinese_font_path(extra_candidates: Optional[List[Path]] = None) -> Optional[Tuple[Path, bool]]:
    """返回第一个有效中文字体路径，或 None。"""
    candidates = iter_chinese_font_candidates(extra_candidates)
    return candidates[0] if candidates else None


def resolve_docx_font_name(extra_candidates: Optional[List[Path]] = None) -> str:
    """返回 python-docx 可用的中文字体显示名；无字体时 raise RuntimeError。"""
    resolved = resolve_chinese_font_path(extra_candidates)
    if not resolved:
        raise RuntimeError(
            "未找到可用的中文字体。请将 SimSun.ttf 放入项目 fonts 目录，"
            "或确认系统已安装中文字体（如宋体、微软雅黑）。"
        )
    font_path, _ = resolved
    stem = font_path.stem.lower()
    for key, name in _FONT_PATH_TO_DOCX_NAME.items():
        if key in stem:
            return name
    return "宋体"


def apply_docx_run_font(
    run: Any,
    font_name: str,
    size_pt: float,
    *,
    color_rgb: Optional[Tuple[int, int, int]] = None,
    bold: bool = False,
) -> None:
    """设置 docx run 字体（含 w:rFonts w:eastAsia，避免中文 fallback）。"""
    from docx.shared import Pt, RGBColor
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    run.font.name = font_name
    run.font.size = Pt(size_pt)
    run.bold = bold
    if color_rgb is not None:
        run.font.color.rgb = RGBColor(*color_rgb)

    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:ascii"), font_name)
    rfonts.set(qn("w:hAnsi"), font_name)
    rfonts.set(qn("w:eastAsia"), font_name)
    rfonts.set(qn("w:cs"), font_name)


def register_reportlab_chinese_fonts(
    regular_name: str = "SimSun",
    bold_name: str = "SimSun-Bold",
    extra_candidates: Optional[List[Path]] = None,
) -> Tuple[str, str]:
    """
    注册 ReportLab 中文字体，返回 (regular_name, effective_bold_name)。
    若粗体与 regular 同源，返回 (regular_name, regular_name) 供调用方统一使用 regular。
    """
    try:
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
    except ImportError as e:
        raise RuntimeError("请先安装: pip install reportlab") from e

    candidates = iter_chinese_font_candidates(extra_candidates)
    if not candidates:
        raise RuntimeError(
            "未找到可用的中文字体。请将 SimSun.ttf 放入项目 fonts 目录，"
            "或确认系统已安装中文字体（如宋体、微软雅黑）。"
        )

    last_error: Optional[Exception] = None

    def _register_font(name: str, path: str, ttc: bool) -> None:
        if ttc:
            try:
                pdfmetrics.registerFont(TTFont(name, path, subfontIndex=0))
            except TypeError:
                pdfmetrics.registerFont(TTFont(name, path))
        else:
            pdfmetrics.registerFont(TTFont(name, path))

    for font_path_obj, is_ttc in candidates:
        font_path_str = str(font_path_obj)
        try:
            _register_font(regular_name, font_path_str, is_ttc)

            bold_path_str: Optional[str] = None
            bold_is_ttc = False
            for bold_obj, bold_ttc in iter_bold_font_candidates():
                if str(bold_obj.resolve()) != str(font_path_obj.resolve()):
                    bold_path_str = str(bold_obj)
                    bold_is_ttc = bold_ttc
                    break

            bold_same_as_regular = True
            if bold_path_str:
                try:
                    _register_font(bold_name, bold_path_str, bold_is_ttc)
                    bold_same_as_regular = False
                except Exception:
                    _register_font(bold_name, font_path_str, is_ttc)
            else:
                _register_font(bold_name, font_path_str, is_ttc)

            pdfmetrics.registerFontFamily(
                regular_name,
                normal=regular_name,
                bold=bold_name,
                italic=regular_name,
                boldItalic=bold_name,
            )

            if bold_same_as_regular:
                return regular_name, regular_name
            return regular_name, bold_name
        except Exception as e:
            last_error = e
            continue

    raise RuntimeError(
        f"注册中文字体失败: {last_error}\n"
        "请确认 fonts 目录或系统字体文件有效且可读。"
    ) from last_error
