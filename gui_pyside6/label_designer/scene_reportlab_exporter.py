# -*- coding: utf-8 -*-
"""
GHS 标签设计器 - 场景矢量导出（ReportLab）

设计目标：
- 导出的 PDF 不再是“整页位图”，而是 Text/线条为矢量（中文可选/可复制）。
- 尽量按 LabelScene 中每个图元的当前位置绘制（所见即所得）。
- 文字：使用 ReportLab Paragraph 绘制（支持中文字体）。
- 象形图：优先 SVG（矢量），失败回退 PNG。
- Logo/自定义图片/二维码：位图嵌入（不影响中文矢量主诉求）。
"""

from __future__ import annotations

import io
import os
import re
from pathlib import Path
from typing import Any, Dict, Iterable, Optional, Tuple

from PySide6.QtGui import QColor

from .canvas import LabelScene
from .items import (
    GHSBorderItem,
    GHSDividerItem,
    GHSPictogramItem,
    GHSQRCodeItem,
    GHSTextItem,
    GHSImageItem,
    GHSLogoItem,
)

_MM_TO_PT = 2.834645669291339
mm = _MM_TO_PT


def _qcolor_to_hex(c: QColor) -> str:
    return f"#{c.red():02x}{c.green():02x}{c.blue():02x}"


def _escape_for_paragraph(s: str) -> str:
    """ReportLab Paragraph 需要对 & < > 做转义；我们只支持少量标签（主要是 <br/>）。"""
    s = (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    # 保留换行为段内换行
    s = s.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "<br/>")
    return s


def _markup_to_lines(text_markup: str) -> list[list[tuple[str, bool]]]:
    """
    将我们可控的 Paragraph markup（<b>...</b> 与 <br/>）转为行结构：
    每一行是若干段，段包含（text, boldFlag）。
    """
    s = (text_markup or "").strip()
    lines: list[list[tuple[str, bool]]] = []
    line: list[tuple[str, bool]] = []
    buf: list[str] = []
    bold = False

    def _flush_buf() -> None:
        nonlocal buf, line
        if buf:
            line.append(("".join(buf), bold))
            buf = []

    i = 0
    while i < len(s):
        # <br/> or <br>
        # 兼容 <br/>, <br />, <br>
        if s[i] == "<" and s[i:i+3].lower() == "<br":
            end = s.find(">", i)
            if end < 0:
                break
            _flush_buf()
            lines.append(line)
            line = []
            i = end + 1
            continue

        # <b>
        if s[i:i+3].lower() == "<b>":
            _flush_buf()
            bold = True
            i += 3
            continue

        # </b>
        if s[i:i+4].lower() == "</b>":
            _flush_buf()
            bold = False
            i += 4
            continue

        # 其它未知标签：直接跳过
        if s[i] == "<":
            end = s.find(">", i)
            if end < 0:
                break
            i = end + 1
            continue

        buf.append(s[i])
        i += 1

    _flush_buf()
    # 即使最后一行为空，也要至少返回一行，保证 drawString 有机会触发
    if not lines and not line:
        return [[("", False)]]
    if line or not lines:
        lines.append(line)
    return lines


def _markup_to_plain(text_markup: str) -> str:
    """从 markup 中尽量提取纯文本（<br/> -> \\n，<b> 标签剔除）。"""
    s = (text_markup or "")
    s = re.sub(r"(?i)<br\s*/?>", "\n", s)
    s = re.sub(r"(?i)</?b[^>]*>", "", s)
    s = re.sub(r"<[^>]+>", "", s)
    return s


def _get_paragraph_markup(item: GHSTextItem) -> str:
    """生成 Paragraph 可控的最小 markup（仅 `<b>` 与 `<br/>`）。

    禁止使用 item.toHtml() 作为正文来源，否则可能把 `<style>...</style>` 中的 CSS 规则当作普通字符写进 PDF。
    """
    from .ghs_layout import ROLE_LABELS, effective_show_role_label, extract_body_text_from_item

    role = getattr(item, "role", "") or ""
    label_prefix = ROLE_LABELS.get(role, "") or ""
    scene = item.scene()
    show_label = effective_show_role_label(item, scene)
    body = extract_body_text_from_item(item)
    body_markup = _escape_for_paragraph(body)

    if not label_prefix:
        return body_markup

    if show_label:
        return f"<b>{_escape_for_paragraph(label_prefix)}</b>{body_markup}"

    return (
        f'<b><font color="#FFFFFF">{_escape_for_paragraph(label_prefix)}</font></b>'
        f"{body_markup}"
    )


def _get_paragraph_alignment(item: GHSTextItem) -> int:
    # Canvas（QGraphicsTextItem）不在文档块上应用 _text_pos_align，文字始终从 item.pos 左端绘制。
    # 紧凑字段的位置已由 pos 表达，PDF 须用 TA_LEFT 才能与画布一致。
    from reportlab.lib.enums import TA_CENTER, TA_RIGHT, TA_LEFT

    try:
        from .border_layout import is_compact_text_item

        if is_compact_text_item(item):
            return TA_LEFT
    except Exception:
        pass

    align = ""
    try:
        v = getattr(item, "text_pos_align", "")
        align = v() if callable(v) else (v or "")
    except Exception:
        align = ""
    if not align:
        align = getattr(item, "_text_pos_align", "") or ""
    if "居中" in align:
        return TA_CENTER
    if "靠右" in align or "居右" in align:
        return TA_RIGHT
    return TA_LEFT


def _scene_mm_to_pt(scene: LabelScene, x_mm: float, y_mm_top: float) -> Tuple[float, float]:
    """将 scene 坐标（左上为原点，单位 mm）转为 reportlab 坐标（左下为原点，单位 pt）。"""
    label_w_pt = float(scene.label_width_mm) * mm
    label_h_pt = float(scene.label_height_mm) * mm
    x_pt = x_mm * mm
    y_pt = label_h_pt - y_mm_top * mm
    return x_pt, y_pt


def _mm_px(scene: LabelScene) -> float:
    return float(getattr(scene, "mm_to_px", 3.78))


def _px_to_mm(scene: LabelScene, px: float) -> float:
    return float(px) / _mm_px(scene)


def _find_pictogram_dir() -> Path:
    # 与 src.ghs_label_reportlab.py 一致：优先使用第一个存在目录，否则回退到项目 pictograms
    # 这里仅做必要的简单处理，保证导出可用。
    # 项目根目录：gui_pyside6/label_designer/scene_reportlab_exporter.py -> parents[2]=MSDS生成/ -> parents[2]?（需要指向 pictograms）
    root = Path(__file__).resolve().parents[2]
    return root / "pictograms"


def _draw_svg_pictogram(c: Any, svg_path: Path, x_pt: float, y_pt: float, w_pt: float, h_pt: float) -> bool:
    """在 reportlab canvas 上绘制 SVG 象形图，失败返回 False。"""
    try:
        from reportlab.graphics import renderPDF
        from svglib.svglib import svg2rlg

        drawing = svg2rlg(str(svg_path))
        if drawing is None:
            return False

        dw = getattr(drawing, "width", 0) or 1
        dh = getattr(drawing, "height", 0) or 1
        scale_x = w_pt / float(dw)
        scale_y = h_pt / float(dh)
        drawing.scale(scale_x, scale_y)
        # renderPDF.draw 在 reportlab 坐标系下以左下角为绘制基准
        renderPDF.draw(drawing, c, x_pt, y_pt)
        return True
    except Exception:
        return False


def _draw_image(c: Any, image_path: str, x_pt: float, y_bottom_pt: float, w_pt: float, h_pt: float) -> None:
    from reportlab.lib.utils import ImageReader

    p = Path(image_path)
    if not p.exists():
        return
    try:
        # preserveAspectRatio=True 时，w/h 是最大值
        c.drawImage(
            ImageReader(str(p)),
            x_pt,
            y_bottom_pt,
            width=w_pt,
            height=h_pt,
            preserveAspectRatio=True,
            mask="auto",
        )
    except Exception:
        pass


def _paragraph_style(font_name: str, font_size_pt: float) -> Any:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.styles import ParagraphStyle

    return ParagraphStyle(
        "GHSSceneText",
        fontName=font_name,
        fontSize=float(font_size_pt),
        leading=float(font_size_pt) * 1.2,
        textColor=colors.black,
        alignment=TA_LEFT,
    )


def export_scene_to_pdf(
    scene: LabelScene,
    form_data: Optional[Dict[str, Any]],
    output_path: str,
    element_visibility: Optional[Dict[str, bool]] = None,
) -> bool:
    """
    将 LabelScene 的图元导出为矢量 PDF。

    element_visibility 目前仅作为“可选扩展”，内部以 item.isVisible() 为准。
    """
    if not isinstance(scene, LabelScene):
        raise TypeError("scene must be LabelScene")

    debug_enabled = os.environ.get("GHS_SCENE_EXPORT_DEBUG", "").strip() == "1"
    debug_lines: list[str] = []
    text_item_total = 0
    text_drawn = 0
    text_failures: list[tuple[str, str]] = []  # (role, err_brief)

    c = None
    saved = False
    try:
        # reportlab setup（延迟导入，避免未安装 reportlab 时直接崩溃）
        try:
            from reportlab.lib import colors
            from reportlab.lib.units import mm as RL_MM
            from reportlab.pdfgen import canvas
            from reportlab.platypus import Paragraph
        except Exception as e:
            raise RuntimeError(f"reportlab 未可用，无法矢量导出：{e}")

        mm = float(RL_MM)
        w_pt = float(scene.label_width_mm) * mm
        h_pt = float(scene.label_height_mm) * mm
        c = canvas.Canvas(output_path, pagesize=(w_pt, h_pt))
        c.setTitle("GHS Label Scene Export")

        # 注册中文字体（确保中文不方框）
        try:
            from src.ghs_label_reportlab import _register_chinese_font

            font_name, font_bold_name = _register_chinese_font()
        except Exception as e:
            if debug_enabled:
                debug_lines.append(f"font_register_failed={e!s}")
            font_name, font_bold_name = "Helvetica", "Helvetica-Bold"

        mm_to_px = _mm_px(scene)

        from .border_layout import prepare_scene_for_export

        export_metrics = prepare_scene_for_export(scene)

        # 按 zValue 绘制（低 z 在前）
        items: Iterable[Any] = list(scene.items())
        items_sorted = sorted(items, key=lambda it: float(getattr(it, "zValue", lambda: 0)()))

        pictogram_dir = _find_pictogram_dir()

        for item in items_sorted:
            try:
                if hasattr(item, "isVisible") and not item.isVisible():
                    continue

                # 1) 边框
                if isinstance(item, GHSBorderItem):
                    border_color = item.border_color
                    border_width_mm = float(item.border_width_mm)
                    stroke_pt = max(0.5, border_width_mm * 2.83)
                    c.setStrokeColor(colors.HexColor(_qcolor_to_hex(border_color)))
                    c.setLineWidth(stroke_pt)
                    if getattr(item, "line_style", "solid") == "dashed":
                        c.setDash(3, 3)
                    else:
                        c.setDash()
                    br = item.sceneBoundingRect()
                    x_pt = float(br.left()) / mm_to_px * mm
                    y_bottom_pt = (float(scene.label_height_mm) - float(br.top()) / mm_to_px - float(br.height()) / mm_to_px) * mm
                    w_border_pt = float(br.width()) / mm_to_px * mm
                    h_border_pt = float(br.height()) / mm_to_px * mm
                    c.rect(x_pt, y_bottom_pt, w_border_pt, h_border_pt, stroke=1, fill=0)
                    c.setDash()
                    continue

                # 2) 分割线
                if isinstance(item, GHSDividerItem):
                    x_mm = _px_to_mm(scene, float(item.pos().x()))
                    y_top_mm = _px_to_mm(scene, float(item.pos().y()))
                    t_mm = float(item.thickness_mm)
                    l_mm = float(item.length_mm)
                    is_h = bool(item.is_horizontal)

                    if is_h:
                        w_draw_mm = l_mm
                        h_draw_mm = t_mm
                    else:
                        w_draw_mm = t_mm
                        h_draw_mm = l_mm

                    x_pt = x_mm * mm
                    y_bottom_pt = (float(scene.label_height_mm) - y_top_mm - h_draw_mm) * mm
                    w_draw_pt = w_draw_mm * mm
                    h_draw_pt = h_draw_mm * mm

                    c.setFillColor(colors.black)
                    c.rect(x_pt, y_bottom_pt, w_draw_pt, h_draw_pt, stroke=0, fill=1)
                    continue

                # 3) 文字
                if isinstance(item, GHSTextItem):
                    # （此分支内部逻辑保持原样；缩进修复后，原有 Paragraph/canvas fallback 逻辑即可恢复运行）
                    text_item_total += 1
                    role = getattr(item, "role", "") or ""
                    plain_text = item.toPlainText() or ""
                    plain_text = plain_text.replace("\r\n", "\n").replace("\r", "\n")
                    plain_text_len = len(plain_text)

                    label_prefix_found = False
                    try:
                        from .ghs_layout import ROLE_LABELS

                        label_prefix = ROLE_LABELS.get(role, "") or ""
                        if label_prefix:
                            label_prefix_found = plain_text.startswith(label_prefix) or plain_text.startswith(
                                label_prefix + "\n"
                            )
                    except Exception:
                        label_prefix_found = False

                    m = export_metrics.get(id(item))
                    if m:
                        x_mm = _px_to_mm(scene, float(m["x_px"]))
                        y_top_mm = _px_to_mm(scene, float(m["y_px"]))
                        width_mm = _px_to_mm(scene, float(m["width_px"]))
                    else:
                        x_mm = _px_to_mm(scene, float(item.pos().x()))
                        y_top_mm = _px_to_mm(scene, float(item.pos().y()))
                        tw_val = 0.0
                        try:
                            tw_attr = getattr(item, "textWidth", None)
                            if callable(tw_attr):
                                tw_val = float(tw_attr() or 0)
                            else:
                                tw_val = float(tw_attr or 0)
                        except Exception:
                            tw_val = 0.0
                        if tw_val > 0.1:
                            width_mm = _px_to_mm(scene, tw_val)
                        else:
                            try:
                                width_px = float(item.boundingRect().width())
                                width_mm = _px_to_mm(scene, width_px)
                            except Exception:
                                width_mm = 0.0
                        if width_mm <= 0.1:
                            width_mm = max(10.0, float(scene.label_width_mm) - 10.0)

                    width_pt = width_mm * mm
                    font_size_pt = float(item.font().pointSize())
                    ps = _paragraph_style(font_name, font_size_pt)
                    ps.alignment = _get_paragraph_alignment(item)

                    # 尽量保留 <b>/<br/>（用于“显示【字段名】”与换行）
                    text_markup = _get_paragraph_markup(item)

                    p_h = 0.0
                    x_pt = x_mm * mm
                    try:
                        p = Paragraph(text_markup, ps)
                        _, p_h = p.wrap(width_pt, 10000)
                        if debug_enabled:
                            debug_lines.append(
                                f"text role={role} canvas_fallback_used=0 paragraph_ok=1 plain_len={plain_text_len} label_prefix_found={int(label_prefix_found)}"
                            )
                    except Exception as e1:
                        # Paragraph 解析/换行失败：回退为纯文本 markup
                        plain_markup = _escape_for_paragraph(item.toPlainText() or "")
                        try:
                            p = Paragraph(plain_markup, ps)
                            _, p_h = p.wrap(width_pt, 10000)
                            if debug_enabled:
                                debug_lines.append(
                                    f"text role={role} canvas_fallback_used=0 paragraph_ok=1(from_plain) plain_len={plain_text_len} label_prefix_found={int(label_prefix_found)}"
                                )
                        except Exception as e2:
                            # canvas 逐行兜底：确保文字层不为空白（可选可复制）
                            plain_text2 = item.toPlainText() or ""
                            if not plain_text2.strip():
                                plain_text2 = _markup_to_plain(text_markup).strip()

                            if not plain_text2:
                                text_failures.append((role, f"CanvasFallbackSkipped: empty plain. ParagraphFail1={e1!s} ParagraphFail2={e2!s}"))
                                continue

                            try:
                                from reportlab.pdfbase import pdfmetrics
                                try:
                                    from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT
                                except Exception:
                                    TA_LEFT, TA_CENTER, TA_RIGHT = 0, 1, 2

                                align_val = getattr(ps, "alignment", TA_LEFT)
                                if align_val not in (TA_LEFT, TA_CENTER, TA_RIGHT):
                                    align_val = TA_LEFT

                                height_mm_box = 0.0
                                try:
                                    height_px = float(item.boundingRect().height())
                                    height_mm_box = _px_to_mm(scene, height_px)
                                except Exception:
                                    height_mm_box = 0.0

                                y_top_pt = (float(scene.label_height_mm) - y_top_mm) * mm
                                y_bottom_box_pt = y_top_pt - (height_mm_box * mm) if height_mm_box > 0.1 else 0.0
                                line_height_pt = font_size_pt * 1.2
                                baseline0 = y_top_pt - font_size_pt * 0.8

                                parsed_lines = _markup_to_lines(text_markup)
                                has_any_text = any(seg[0] for ln in parsed_lines for seg in ln)
                                if not has_any_text:
                                    parsed_lines = [[(ln, False)] for ln in (plain_text2.split("\n") if plain_text2 else [""])]

                                wrapped_count = 0
                                render_line_index = 0

                                for ln in parsed_lines:
                                    line_chars: list[tuple[str, bool]] = []
                                    for seg_text, seg_bold in ln:
                                        if not seg_text:
                                            continue
                                        for ch in str(seg_text):
                                            line_chars.append((ch, bool(seg_bold)))

                                    if not line_chars:
                                        render_line_index += 1
                                        continue

                                    wrapped: list[tuple[list[tuple[str, bool]], float]] = []
                                    cur_chars: list[tuple[str, bool]] = []
                                    cur_w = 0.0
                                    for ch, seg_bold in line_chars:
                                        f_name = font_bold_name if seg_bold else font_name
                                        ch_w = pdfmetrics.stringWidth(ch, f_name, font_size_pt)
                                        if cur_chars and cur_w + ch_w > width_pt:
                                            wrapped.append((cur_chars, cur_w))
                                            cur_chars = [(ch, seg_bold)]
                                            cur_w = ch_w
                                        else:
                                            cur_chars.append((ch, seg_bold))
                                            cur_w += ch_w
                                    if cur_chars:
                                        wrapped.append((cur_chars, cur_w))

                                    for chars, line_w in wrapped:
                                        y = baseline0 - render_line_index * line_height_pt
                                        if height_mm_box > 0.1 and y < (y_bottom_box_pt - font_size_pt):
                                            break

                                        if align_val == TA_CENTER:
                                            x_line = x_pt + (width_pt - line_w) / 2.0
                                        elif align_val == TA_RIGHT:
                                            x_line = x_pt + (width_pt - line_w)
                                        else:
                                            x_line = x_pt

                                        x_cursor = x_line
                                        cur_bold = chars[0][1]
                                        seg_buf = []
                                        for ch, seg_bold in chars:
                                            if seg_bold != cur_bold:
                                                seg_text = "".join(seg_buf)
                                                font_to_use = font_bold_name if cur_bold else font_name
                                                c.setFont(font_to_use, font_size_pt)
                                                c.drawString(x_cursor, y, seg_text)
                                                x_cursor += pdfmetrics.stringWidth(seg_text, font_to_use, font_size_pt)
                                                seg_buf = [ch]
                                                cur_bold = seg_bold
                                            else:
                                                seg_buf.append(ch)
                                        if seg_buf:
                                            seg_text = "".join(seg_buf)
                                            font_to_use = font_bold_name if cur_bold else font_name
                                            c.setFont(font_to_use, font_size_pt)
                                            c.drawString(x_cursor, y, seg_text)
                                            x_cursor += pdfmetrics.stringWidth(seg_text, font_to_use, font_size_pt)

                                        wrapped_count += 1
                                        render_line_index += 1

                                if wrapped_count > 0:
                                    text_drawn += 1
                                    if debug_enabled:
                                        debug_lines.append(
                                            f"text role={role} canvas_fallback_used=1 paragraph_ok=0 wrapped_lines={wrapped_count} plain_len={len(plain_text2)} label_prefix_found={int(label_prefix_found)} ParagraphFail1={e1!s} ParagraphFail2={e2!s}"
                                        )
                                    continue

                                text_failures.append((role, f"CanvasFallbackDrawSkipped: wrapped_count=0. ParagraphFail1={e1!s} ParagraphFail2={e2!s}"))
                            except Exception as e3:
                                text_failures.append((role, f"CanvasFallbackException={e3!s}. ParagraphFail1={e1!s} ParagraphFail2={e2!s}"))
                            continue

                    # y 坐标：用 boundingRect 高度校准，降低 wrap 高度与 Qt 不一致导致的裁切风险
                    try:
                        height_px = float(item.boundingRect().height())
                        height_mm = _px_to_mm(scene, height_px)
                    except Exception:
                        height_mm = 0.0

                    if height_mm > 0.1:
                        y_bottom_pt = (float(scene.label_height_mm) - y_top_mm - height_mm) * mm
                    else:
                        y_bottom_pt = (float(scene.label_height_mm) - y_top_mm) * mm - p_h

                    p.drawOn(c, x_pt, y_bottom_pt)
                    text_drawn += 1
                    continue

                # 4) 象形图（SVG优先）
                if isinstance(item, GHSPictogramItem):
                    code = getattr(item, "pictogram_code", "") or getattr(item, "_pictogram_code", "")
                    code = str(code or "").strip().upper()
                    if not code:
                        continue

                    size_mm = float(getattr(item, "_size_mm", 25.0))
                    x_mm = _px_to_mm(scene, float(item.pos().x()))
                    y_top_mm = _px_to_mm(scene, float(item.pos().y()))

                    x_pt = x_mm * mm
                    w_pt = size_mm * mm
                    h_pt2 = size_mm * mm
                    y_bottom_pt = (float(scene.label_height_mm) - y_top_mm - size_mm) * mm

                    svg_path = pictogram_dir / f"{code}.svg"
                    png_path = pictogram_dir / f"{code}.png"

                    # 某些环境下 svglib/rlpycairo 可能不可用或导致底层渲染异常；
                    # 提供环境变量强制 PNG，保证导出可用（默认仍优先 SVG）。
                    force_png = os.environ.get("GHS_PICTOGRAM_FORCE_PNG", "").strip() == "1"

                    if (not force_png) and svg_path.exists():
                        ok = _draw_svg_pictogram(c, svg_path, x_pt, y_bottom_pt, w_pt, h_pt2)
                        if ok:
                            continue
                    if png_path.exists():
                        _draw_image(c, str(png_path), x_pt, y_bottom_pt, w_pt, h_pt2)
                    continue

                # 5) 二维码（位图）
                if isinstance(item, GHSQRCodeItem):
                    size_mm = float(getattr(item, "qr_size_mm", 15.0))
                    x_mm = _px_to_mm(scene, float(item.pos().x()))
                    y_top_mm = _px_to_mm(scene, float(item.pos().y()))
                    x_pt = x_mm * mm
                    y_bottom_pt = (float(scene.label_height_mm) - y_top_mm - size_mm) * mm
                    w_pt2 = size_mm * mm
                    h_pt2 = size_mm * mm

                    content = getattr(item, "qr_content", "") or ""
                    if not str(content).strip() and form_data is not None:
                        try:
                            from .qr_content import build_msds_summary_text

                            content = build_msds_summary_text(form_data)
                        except Exception:
                            content = ""

                    qr_bytes = None
                    try:
                        from src.ghs_label_reportlab import _generate_qr_png_bytes

                        qr_bytes = _generate_qr_png_bytes(content or "")
                    except Exception:
                        qr_bytes = None

                    if qr_bytes:
                        from reportlab.lib.utils import ImageReader

                        img_reader = ImageReader(io.BytesIO(qr_bytes))
                        c.drawImage(img_reader, x_pt, y_bottom_pt, width=w_pt2, height=h_pt2, preserveAspectRatio=True, mask="auto")
                    continue

                # 6) Logo/自定义图片（位图）
                if isinstance(item, (GHSLogoItem, GHSImageItem)):
                    x_mm = _px_to_mm(scene, float(item.pos().x()))
                    y_top_mm = _px_to_mm(scene, float(item.pos().y()))
                    x_pt = x_mm * mm

                    if isinstance(item, GHSLogoItem):
                        path = getattr(item, "logo_path", "") or getattr(item, "_logo_path", "")
                        size_mm = float(getattr(item, "_logo_size_mm", 14.0))
                    else:
                        path = getattr(item, "image_path", "") or getattr(item, "_image_path", "")
                        size_mm = float(getattr(item, "_size_mm", 30.0))

                    y_bottom_pt = (float(scene.label_height_mm) - y_top_mm - size_mm) * mm
                    w_pt2 = size_mm * mm
                    h_pt2 = size_mm * mm
                    _draw_image(c, str(path or ""), x_pt, y_bottom_pt, w_pt2, h_pt2)
                    continue

            except Exception as e:
                # 单个图元失败不影响整个导出
                if debug_enabled and isinstance(item, GHSTextItem):
                    text_failures.append((getattr(item, "role", ""), f"ItemFail={e!s}"))
                continue

        # Debug 输出（仅在 GHS_SCENE_EXPORT_DEBUG=1 时写文件）
        if debug_enabled:
            debug_lines.append(f"output_pdf={output_path}")
            debug_lines.append(f"text_item_total={text_item_total}")
            debug_lines.append(f"text_drawn={text_drawn}")
            debug_lines.append(f"text_failures_count={len(text_failures)}")
            for role, err in text_failures[:200]:
                debug_lines.append(f"- role={role} err={err}")

            debug_path = f"{output_path}.debug.txt"
            try:
                with open(debug_path, "w", encoding="utf-8") as f:
                    f.write("\n".join(debug_lines))
            except Exception:
                pass

        # 若场景里存在文字图元，但全部未成功渲染，则返回 False 给上层明确报错
        if text_item_total > 0 and text_drawn == 0:
            return False
        return True
    except Exception as e:
        if debug_enabled:
            debug_lines.append(f"scene_export_exception={e!s}")
            debug_lines.append(f"exception_type={type(e).__name__}")
            debug_path = f"{output_path}.debug.txt"
            try:
                with open(debug_path, "w", encoding="utf-8") as f:
                    f.write("\n".join(debug_lines))
            except Exception:
                pass
        return False
    finally:
        # 避免 canvas 未初始化时调用 save；避免重复保存
        try:
            if c is not None and not saved:
                c.save()
                saved = True
        except Exception:
            pass

