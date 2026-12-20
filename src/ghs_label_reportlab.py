# -*- coding: utf-8 -*-
"""
GHS 标签 ReportLab 矢量渲染器
纯 ReportLab 绘制，与 Qt 画布解耦，支持批处理无头运行。
"""

from __future__ import annotations

import io
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

_PROJECT_ROOT = Path(__file__).resolve().parent.parent

# 布局参数（与 ghs_layout 对齐）
MARGIN_MM = 5.0
LOGO_HEIGHT_MM = 14.0
PICTOGRAM_SIZE_MM = 25.0
QR_SIZE_MM = 15.0

# 默认元素可见性（与 batch/ghs_element_roles.GHS_ELEMENT_KEYS 保持一致）
_DEFAULT_ELEMENT_KEYS = [
    "logo", "product_name", "ingredient_info", "signal_word", "pictogram",
    "h_statement", "p_statement", "storage", "disposal",
    "net_weight", "gross_weight", "production_date", "production_batch",
    "supplier_info", "qr",
]
DEFAULT_ELEMENT_VISIBILITY: Dict[str, bool] = {k: True for k in _DEFAULT_ELEMENT_KEYS}

# 候选字体文件名：先项目 fonts/，再系统字体目录
_FONT_CANDIDATES = ["simsun.ttc", "simsunb.ttf", "msyh.ttc", "SimSun.ttf", "simhei.ttf", "msyhbd.ttc"]
_BOLD_CANDIDATES = ["simsunb.ttf", "msyhbd.ttc", "simhei.ttf"]

# 用于粗体注册后探测：宽度异常则回落到正文字体，避免标题行 tofu
_CJK_BOLD_PROBE = "中文【产品】信号"


def _font_search_dirs() -> List[Path]:
    """收集可能包含中文字体的目录：项目 fonts、当前工作目录、可执行文件同级。"""
    dirs: List[Path] = []
    # 1) 本模块所在项目根下的 fonts
    dirs.append(_PROJECT_ROOT / "fonts")
    # 2) 当前工作目录及 cwd/fonts
    try:
        cwd = Path(os.getcwd())
        dirs.append(cwd / "fonts")
        dirs.append(cwd)
    except Exception:
        pass
    # 3) 若由脚本/可执行文件启动，其所在目录及 fonts
    if getattr(sys, "frozen", False) and getattr(sys, "executable", None):
        exe_dir = Path(sys.executable).resolve().parent
        dirs.append(exe_dir / "fonts")
        dirs.append(exe_dir)
    # 4) Windows 系统字体目录
    if sys.platform == "win32":
        windir = os.environ.get("WINDIR", "C:\\Windows")
        dirs.append(Path(windir) / "Fonts")
    return dirs


def _find_font_path(candidates: List[str], search_dirs: List[Path]) -> Optional[Path]:
    for d in search_dirs:
        if not d.exists():
            continue
        for name in candidates:
            p = d / name
            if p.exists():
                return p
    return None


def _pictogram_search_dirs() -> List[Path]:
    """收集可能包含 GHS 象形图的目录，与字体目录解析顺序一致。"""
    dirs: List[Path] = []
    dirs.append(_PROJECT_ROOT / "pictograms")
    try:
        cwd = Path(os.getcwd())
        dirs.append(cwd / "pictograms")
        dirs.append(cwd)
    except Exception:
        pass
    if getattr(sys, "frozen", False) and getattr(sys, "executable", None):
        exe_dir = Path(sys.executable).resolve().parent
        dirs.append(exe_dir / "pictograms")
        dirs.append(exe_dir)
    return dirs


def _find_pictogram_dir() -> Path:
    """返回第一个存在 GHS07.svg 或 GHS07.png 的象形图目录，否则返回项目根下 pictograms。"""
    try:
        from src.ghs_pictogram_paths import get_pictogram_path
        for d in _pictogram_search_dirs():
            if d.exists() and get_pictogram_path(d, "GHS07") is not None:
                return d
    except ImportError:
        for d in _pictogram_search_dirs():
            if d.exists() and ((d / "GHS07.svg").exists() or (d / "GHS07.png").exists()):
                return d
    return _PROJECT_ROOT / "pictograms"


def _register_chinese_font() -> Tuple[str, str]:
    """注册中文字体；优先项目 fonts，其次系统字体；失败时记录日志并抛出，避免静默使用 Helvetica。"""
    import logging
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    log = logging.getLogger(__name__)
    search_dirs = _font_search_dirs()
    font_path = _find_font_path(_FONT_CANDIDATES, search_dirs)
    bold_path = _find_font_path(_BOLD_CANDIDATES, search_dirs)
    if not font_path:
        log.warning(
            "未找到中文字体文件，尝试过的目录: %s", [str(d) for d in search_dirs]
        )
        raise RuntimeError(
            "未找到中文字体（simsun.ttc / msyh.ttc 等）。请将字体放入项目 fonts 目录或安装系统宋体/微软雅黑。"
        )
    font_str = str(font_path.resolve())
    bold_str = str(bold_path.resolve()) if bold_path else None

    def _register_ttf(name: str, path: str, subfont_index: Optional[int] = 0) -> bool:
        try:
            if subfont_index is not None and path.lower().endswith(".ttc"):
                pdfmetrics.registerFont(TTFont(name, path, subfontIndex=subfont_index))
            else:
                pdfmetrics.registerFont(TTFont(name, path))
            return True
        except TypeError:
            if subfont_index is not None:
                try:
                    pdfmetrics.registerFont(TTFont(name, path))
                    return True
                except Exception:
                    pass
            return False
        except Exception:
            return False

    def _bold_ttc_indices(path: str) -> List[int]:
        if path.lower().endswith(".ttc"):
            return [0, 1, 2, 3]
        return [0]

    def _cjk_width_ok(bold_font_name: str) -> bool:
        try:
            w_b = float(pdfmetrics.stringWidth(_CJK_BOLD_PROBE, bold_font_name, 12.0))
            w_r = float(pdfmetrics.stringWidth(_CJK_BOLD_PROBE, "GHSFont", 12.0))
        except Exception:
            return False
        if w_r <= 0:
            return w_b > 0
        return w_b > 0 and w_b >= w_r * 0.45

    # --- GHSFont（普通）---
    font_ok = False
    regular_ttc_idx: Optional[int] = None
    # TTC：尝试多个 subfontIndex，避免选错分区导致中文缺字/方框
    if font_str.lower().endswith(".ttc"):
        for idx in (0, 1, 2, 3):
            if _register_ttf("GHSFont", font_str, idx):
                font_ok = True
                regular_ttc_idx = idx
                break
        if not font_ok and _register_ttf("GHSFont", font_str, None):
            font_ok = True
            regular_ttc_idx = None
    else:
        font_ok = _register_ttf("GHSFont", font_str, 0)

    if not font_ok:
        raise RuntimeError(f"无法注册字体文件: {font_str}")

    # --- GHSFont-Bold：优先与正文同一 TTC 的相邻分面（如 msyh.ttc 0=Regular 1=Bold），再独立粗体文件；探测宽度避免 tofu ---
    bold_trials: List[Tuple[str, int]] = []
    seen: Set[Tuple[str, int]] = set()

    def _add_trial(p: str, idx: int) -> None:
        key = (p, idx)
        if key in seen:
            return
        seen.add(key)
        bold_trials.append(key)

    if font_str.lower().endswith(".ttc") and regular_ttc_idx is not None:
        nxt = regular_ttc_idx + 1
        if nxt <= 3:
            _add_trial(font_str, nxt)
        for idx in (0, 1, 2, 3):
            if idx != regular_ttc_idx:
                _add_trial(font_str, idx)
    elif font_str.lower().endswith(".ttc"):
        for idx in (0, 1, 2, 3):
            _add_trial(font_str, idx)

    if bold_str:
        for idx in _bold_ttc_indices(bold_str):
            _add_trial(bold_str, idx)

    bold_ok = False
    for probe_i, (trial_path, subidx) in enumerate(bold_trials):
        sub: Optional[int] = subidx if trial_path.lower().endswith(".ttc") else None
        probe = f"__GHSBoldProbe{probe_i}"
        if not _register_ttf(probe, trial_path, sub):
            continue
        if not _cjk_width_ok(probe):
            continue
        if _register_ttf("GHSFont-Bold", trial_path, sub) and _cjk_width_ok("GHSFont-Bold"):
            bold_ok = True
            break

    if not bold_ok:
        log.debug(
            "GHSFont-Bold 未通过中文探测，标题将与正文共用 GHSFont"
        )

    log.debug(
        "GHS 标签使用中文字体: font=%s, bold=%s",
        font_str,
        "GHSFont-Bold" if bold_ok else font_str,
    )
    return "GHSFont", ("GHSFont-Bold" if bold_ok else "GHSFont")


def _ensure_unicode(s: Any) -> str:
    """确保为 str（Unicode）；若为 bytes 则按 utf-8/gbk 解码，避免 PDF 乱码。"""
    if s is None:
        return ""
    if isinstance(s, str):
        return s
    if isinstance(s, bytes):
        for enc in ("utf-8", "gbk", "gb2312", "latin1"):
            try:
                return s.decode(enc)
            except (UnicodeDecodeError, LookupError):
                continue
        return s.decode("utf-8", errors="replace")
    return str(s)


def _get_section_value(sections: Dict, section_id: str, label_keywords: List[str]) -> str:
    items = sections.get(section_id) or []
    for item in items:
        label = (item.get("label") or "").strip().replace("：", "").replace(":", "")
        for kw in label_keywords:
            if kw in label or label in kw:
                return (item.get("value") or "").strip()
    return ""


def _draw_svg_pictogram(canvas, svg_path: str, x: float, y: float, width: float, height: float) -> None:
    """在 canvas 上绘制 SVG 象形图（矢量透明）；依赖 svglib。"""
    try:
        from reportlab.graphics import renderPDF
        from svglib.svglib import svg2rlg
        drawing = svg2rlg(svg_path)
        if drawing is None:
            return
        w = getattr(drawing, "width", 0) or 1
        h = getattr(drawing, "height", 0) or 1
        scale_x = width / float(w)
        scale_y = height / float(h)
        drawing.scale(scale_x, scale_y)
        renderPDF.draw(drawing, canvas, x, y)
    except Exception:
        pass


def _parse_ghs_pictograms(text: str) -> List[str]:
    import re
    codes = re.findall(r"\b(GHS\d{2})\b", str(text or ""), re.IGNORECASE)
    return list(dict.fromkeys(c.upper() for c in codes))


def _parse_h_codes(text: str) -> List[str]:
    try:
        from src.classification.rules import extract_h_codes
        return extract_h_codes(text)
    except ImportError:
        import re
        codes = re.findall(r"\b(H\d{3}[A-Za-z]*)\b", str(text or ""))
        return list(dict.fromkeys(c for c in codes))


def _parse_p_codes(text: str) -> List[str]:
    try:
        from src.classification.rules import extract_p_codes
        return extract_p_codes(text)
    except ImportError:
        import re
        codes = re.findall(r"\b(P\d{3}(?:\+P\d{3})*(?:\[[^\]]+\])?)\b", str(text or ""))
        return list(dict.fromkeys(c.upper() for c in codes))


def _get_ingredients_from_section3(sections: Dict) -> List[Dict]:
    out = []
    sec3 = sections.get("section3") or []
    for item in sec3:
        if (item.get("label") or "").strip() != "成分行":
            continue
        value = (item.get("value") or "").strip()
        if not value:
            continue
        parts = value.split("\t")
        chinese = (parts[0] if len(parts) > 0 else "").strip()
        english = (parts[1] if len(parts) > 1 else "").strip()
        cas = (parts[2] if len(parts) > 2 else "").strip()
        conc = (parts[3] if len(parts) > 3 else "").strip()
        if chinese or english or cas:
            out.append({"chinese_name": chinese, "english_name": english, "cas": cas, "concentration": conc})
    return out


def _format_ingredient_summary(ingredients: List[Dict]) -> str:
    parts = []
    for ing in (ingredients or [])[:5]:
        name = (ing.get("chinese_name") or ing.get("cas") or "").strip()
        conc = (ing.get("concentration") or "0").replace("%", "").strip()
        if name:
            parts.append(f"{name} {conc}%")
    return " ".join(parts)


def _generate_qr_png_bytes(text: str, size_px: int = 150) -> Optional[bytes]:
    """使用 Segno 生成二维码 PNG 字节"""
    try:
        import segno
    except ImportError:
        return None
    content = (text or "").strip() or " "
    qr = segno.make(content, error="m", encoding="utf-8")
    buf = io.BytesIO()
    qr.save(buf, kind="png", scale=6)
    buf.seek(0)
    return buf.getvalue()


def render_ghs_label_to_pdf(
    form_data: Dict[str, Any],
    output_path: str,
    template_dict: Optional[Dict] = None,
    element_visibility: Optional[Dict[str, bool]] = None,
    label_size_mm: Tuple[float, float] = (105, 148),
    dpi: int = 300,
) -> bool:
    """
    将 form_data 按模板和元素可见性渲染为 PDF。
    纯 ReportLab 矢量绘制，支持批处理无头运行。
    """
    try:
        from reportlab.lib import colors
        from reportlab.lib.units import mm
        from reportlab.pdfgen import canvas
    except ImportError:
        return False

    vis = {**DEFAULT_ELEMENT_VISIBILITY, **(element_visibility or {})}
    w_mm, h_mm = label_size_mm

    font_name, font_bold = _register_chinese_font()

    sections = form_data.get("sections") or {}
    product_name = _ensure_unicode(
        form_data.get("productName") or _get_section_value(sections, "section1", ["产品名称"]) or "产品名称"
    )
    signal_word = _ensure_unicode(_get_section_value(sections, "section2", ["信号词"]) or "")
    # 仅“危险/警告”是 GHS 信号词；环境危害等无信号词时不能伪造“警告”。
    if signal_word not in ("危险", "警告"):
        signal_word = ""

    ghs_text = _get_section_value(sections, "section2", ["GHS象形图"])
    pictogram_codes = _parse_ghs_pictograms(ghs_text)
    # 未分类/无象形图时不能默认补骷髅或感叹号。

    h_text = _get_section_value(sections, "section2", ["危险性说明"])
    p_text = _get_section_value(sections, "section2", ["防范说明"])
    h_codes = _parse_h_codes(h_text)
    p_codes = _parse_p_codes(p_text)

    H_CODE_SEVERITY: Dict[str, int] = {
        "H302": 2, "H312": 2, "H314": 4, "H315": 2, "H317": 3, "H318": 4, "H319": 2,
        "H330": 4, "H331": 3, "H332": 2, "H334": 3, "H335": 2, "H336": 2,
        "H340": 4, "H341": 3, "H350": 4, "H351": 3, "H360": 4, "H361": 3,
        "H370": 4, "H371": 3, "H372": 3, "H373": 2, "H400": 3, "H410": 3,
    }
    h_sorted = sorted(h_codes, key=lambda c: (H_CODE_SEVERITY.get(c.upper(), 0), c), reverse=True)
    p_sorted = sorted(p_codes, key=lambda c: (len(c), c))
    h_top5, p_top5 = h_sorted[:5], p_sorted[:5]

    try:
        from gui_pyside6.label_designer.hp_text_resolver import resolve_h_code, resolve_p_code
    except ImportError:
        resolve_h_code = lambda x: x
        resolve_p_code = lambda x: x
    # 没有解析到 H/P 代码时必须为空；不得默认伪造 H302/P264 危险说明。
    h_lines = h_top5 if h_top5 else []
    p_lines = p_top5 if p_top5 else []
    h_display = _ensure_unicode("\n".join(resolve_h_code(h) for h in h_lines))
    # 使用 format_p_statements 按类别分组显示
    try:
        from src.auto_fill import format_p_statements
        p_display = _ensure_unicode(format_p_statements(p_lines))
    except Exception:
        # 回退到原来的方式
        p_display = _ensure_unicode("\n".join(resolve_p_code(p) for p in p_lines))

    company = _ensure_unicode(_get_section_value(sections, "section1", ["公司", "公司名称"]))
    address = _ensure_unicode(_get_section_value(sections, "section1", ["地址"]))
    phone = _ensure_unicode(_get_section_value(sections, "section1", ["电话", "紧急联络信息"]))
    email = _ensure_unicode(_get_section_value(sections, "section1", ["Email", "邮箱"]))
    supplier_lines = [x for x in [company, address, phone, email] if x]
    supplier_text = "\n".join(supplier_lines) if supplier_lines else ""

    ingredients = _get_ingredients_from_section3(sections)
    if not ingredients:
        ingredients = form_data.get("ingredients") or []
    ingredient_summary = _ensure_unicode(_format_ingredient_summary(ingredients))

    storage_text = _ensure_unicode(_get_section_value(sections, "section7", ["储存", "储存条件", "储存注意事项"]))
    disposal_text = _ensure_unicode(_get_section_value(sections, "section13", ["废弃处置前应参阅法规"]))
    net_weight = _ensure_unicode(form_data.get("net_weight") or "")
    gross_weight = _ensure_unicode(form_data.get("gross_weight") or "")
    production_date = _ensure_unicode(form_data.get("production_date") or "")
    production_batch = _ensure_unicode(form_data.get("production_batch") or "")

    logo_path = form_data.get("logo_path") or ""
    tpl = template_dict or {}
    border_color = tpl.get("border_color", "#e74c3c")
    border_width_mm = float(tpl.get("border_width_mm", 1.0))
    try:
        border_c = colors.HexColor(border_color)
    except Exception:
        border_c = colors.HexColor("#e74c3c")

    c = canvas.Canvas(output_path, pagesize=(w_mm * mm, h_mm * mm))
    c.setTitle("GHS Label")

    def draw_text(x: float, y: float, text: str, font: str = font_name, size: int = 10, bold: bool = False):
        c.setFont(font_bold if bold else font, size)
        for line in (_ensure_unicode(text) or "").split("\n"):
            c.drawString(x, h_mm * mm - y, line or "")
            y += size * 1.2

    # 边框（border_width_mm 转为 points，约 2.83 pt/mm）
    c.setStrokeColor(border_c)
    c.setLineWidth(max(0.5, border_width_mm * 2.83))
    c.rect(0, 0, w_mm * mm, h_mm * mm)

    y = MARGIN_MM * mm

    # Logo 右上
    if vis.get("logo") and logo_path and Path(logo_path).exists():
        try:
            from reportlab.lib.utils import ImageReader

            img_reader = ImageReader(logo_path)
            iw, ih = img_reader.getSize()
            scale = min((LOGO_HEIGHT_MM * mm) / ih, (40 * mm) / iw)
            w_logo = min(iw * scale, 40 * mm)
            h_logo = min(ih * scale, LOGO_HEIGHT_MM * mm)
            c.drawImage(
                img_reader,
                (w_mm - MARGIN_MM - 40) * mm,
                h_mm * mm - y - LOGO_HEIGHT_MM * mm,
                width=w_logo,
                height=h_logo,
                preserveAspectRatio=True,
                mask="auto",
            )
        except Exception:
            pass

    # 产品名称
    if vis.get("product_name"):
        c.setFont(font_bold, 11)
        c.drawString(MARGIN_MM * mm, h_mm * mm - y, f"【产品名称】{product_name}")
        y += 14

    # 成分信息
    if vis.get("ingredient_info", True) and ingredient_summary:
        c.setFont(font_name, 8)
        c.drawString(MARGIN_MM * mm, h_mm * mm - y, f"【主要成分】{ingredient_summary}")
        y += 14

    # 信号词
    if vis.get("signal_word") and signal_word:
        c.setFont(font_bold, 10)
        c.drawString(MARGIN_MM * mm, h_mm * mm - y, f"【信号词】{signal_word}")
        y += 20

    content_top = y
    text_width = (w_mm - 2 * MARGIN_MM) * mm

    # 象形图 右侧（优先 SVG 矢量透明，回退 PNG；目录与字体一致的多目录解析）
    if vis.get("pictogram"):
        try:
            from src.ghs_pictogram_paths import get_pictogram_path
        except ImportError:
            def get_pictogram_path(d: Path, code: str):
                p = d / f"{code}.svg"
                if p.exists():
                    return p
                p = d / f"{code}.png"
                return p if p.exists() else None
        pic_y = content_top + (LOGO_HEIGHT_MM + 2) * mm
        pictogram_dir = _find_pictogram_dir()
        box_w = PICTOGRAM_SIZE_MM * mm
        box_h = PICTOGRAM_SIZE_MM * mm
        x_pic = (w_mm - MARGIN_MM - PICTOGRAM_SIZE_MM) * mm
        for code in pictogram_codes[:5]:
            pic_path = get_pictogram_path(pictogram_dir, code)
            if pic_path is None:
                pic_y += (PICTOGRAM_SIZE_MM + 2) * mm
                continue
            pic_path = Path(pic_path)
            y_pic = h_mm * mm - pic_y - box_h
            try:
                if pic_path.suffix.lower() == ".svg":
                    _draw_svg_pictogram(c, str(pic_path), x_pic, y_pic, box_w, box_h)
                else:
                    c.drawImage(
                        str(pic_path), x_pic, y_pic,
                        width=box_w, height=box_h,
                        preserveAspectRatio=True,
                        mask="auto",
                    )
            except Exception:
                pass
            pic_y += (PICTOGRAM_SIZE_MM + 2) * mm

    # H 说明
    if vis.get("h_statement"):
        c.setFont(font_bold, 9)
        c.drawString(MARGIN_MM * mm, h_mm * mm - y, "【危险说明】")
        y += 10
        c.setFont(font_name, 8)
        for line in h_display.split("\n"):
            c.drawString(MARGIN_MM * mm, h_mm * mm - y, _ensure_unicode(line or "")[:80])
            y += 10
        y += 4

    # P 说明
    if vis.get("p_statement"):
        c.setFont(font_bold, 9)
        c.drawString(MARGIN_MM * mm, h_mm * mm - y, "【防范说明】")
        y += 10
        c.setFont(font_name, 8)
        for line in p_display.split("\n"):
            c.drawString(MARGIN_MM * mm, h_mm * mm - y, _ensure_unicode(line or "")[:80])
            y += 10
        y += 4

    # 储存
    if vis.get("storage") and storage_text:
        c.setFont(font_bold, 8)
        c.drawString(MARGIN_MM * mm, h_mm * mm - y, "【储存】")
        y += 10
        c.setFont(font_name, 8)
        for line in (storage_text or "").split("\n"):
            c.drawString(MARGIN_MM * mm, h_mm * mm - y, _ensure_unicode(line or "")[:80])
            y += 10
        y += 4

    # 废弃处置
    if vis.get("disposal") and disposal_text:
        c.setFont(font_bold, 8)
        c.drawString(MARGIN_MM * mm, h_mm * mm - y, "【废弃处置前应参阅法规】")
        y += 10
        c.setFont(font_name, 8)
        for line in (disposal_text or "").split("\n"):
            c.drawString(MARGIN_MM * mm, h_mm * mm - y, _ensure_unicode(line or "")[:80])
            y += 10
        y += 4

    # 净重、毛重、生产日期（受元素可见性控制；与 ghs_layout 一致，允许值为空仍绘制标签前缀）
    c.setFont(font_name, 8)
    if vis.get("net_weight", True):
        c.drawString(MARGIN_MM * mm, h_mm * mm - y, f"【净重】{net_weight}")
        y += 10
    if vis.get("gross_weight", True):
        c.drawString(MARGIN_MM * mm, h_mm * mm - y, f"【毛重】{gross_weight}")
        y += 10
    show_pd = vis.get("production_date", True)
    show_pb = vis.get("production_batch", True)
    if show_pd or show_pb:
        from reportlab.pdfbase.pdfmetrics import stringWidth
        x = MARGIN_MM * mm
        line_y = h_mm * mm - y
        if show_pd:
            pd_text = f"【生产日期】{production_date}"
            c.drawString(x, line_y, pd_text)
            x += stringWidth(pd_text, font_name, 8) + 8
        if show_pb:
            c.drawString(x, line_y, f"【生产批号】{production_batch}")
        y += 10

    # 供应商信息 最下方
    if vis.get("supplier_info") and supplier_text:
        supp_y = (h_mm - MARGIN_MM - 25) * mm
        c.setFont(font_bold, 8)
        c.drawString(MARGIN_MM * mm, h_mm * mm - supp_y, "【供应商信息】")
        c.setFont(font_name, 8)
        for line in supplier_text.split("\n"):
            supp_y += 10
            c.drawString(MARGIN_MM * mm, h_mm * mm - supp_y, _ensure_unicode(line or "")[:80])

    # 二维码 右下
    if vis.get("qr"):
        try:
            from gui_pyside6.label_designer.qr_content import build_msds_summary_text
            qr_text = build_msds_summary_text(form_data)
        except ImportError:
            qr_text = f"产品：{product_name}"
        qr_bytes = _generate_qr_png_bytes(qr_text)
        if qr_bytes:
            try:
                from reportlab.lib.utils import ImageReader
                qr_img = ImageReader(io.BytesIO(qr_bytes))
                qr_size = QR_SIZE_MM * mm
                qr_x = (w_mm - MARGIN_MM - 2 - QR_SIZE_MM) * mm
                qr_y = MARGIN_MM * mm
                c.drawImage(ImageReader(io.BytesIO(qr_bytes)), qr_x, qr_y, width=qr_size, height=qr_size,
                            preserveAspectRatio=True)
            except Exception:
                pass

    c.save()
    return True
