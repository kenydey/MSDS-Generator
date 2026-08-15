# -*- coding: utf-8 -*-
"""
GHS 标签设计器 - GB 15258 智能排版逻辑
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PySide6.QtCore import QRectF

from .canvas import LabelScene, MM_TO_PX
from .hp_text_resolver import resolve_h_code, resolve_p_code
from .items import (
    GHSTextItem,
    GHSPictogramItem,
    GHSQRCodeItem,
    GHSLogoItem,
    GHSBorderItem,
    apply_text_item_font,
)
from PySide6.QtGui import QFont

# H 代码严重程度，数值越大越严重
H_CODE_SEVERITY: Dict[str, int] = {
    "H200": 4, "H201": 4, "H202": 4, "H203": 4, "H204": 3, "H205": 4, "H206": 3, "H207": 3, "H208": 2,
    "H220": 4, "H221": 3, "H222": 4, "H223": 3, "H224": 4, "H225": 3, "H226": 2, "H228": 3, "H229": 3,
    "H230": 4, "H231": 4, "H232": 3, "H240": 4, "H241": 4, "H242": 3, "H250": 4, "H251": 3, "H252": 2,
    "H260": 4, "H261": 3, "H270": 4, "H271": 4, "H272": 3, "H280": 3, "H281": 3, "H290": 2,
    "H300": 4, "H301": 3, "H302": 2, "H304": 4, "H310": 4, "H311": 3, "H312": 2, "H314": 4, "H315": 2,
    "H317": 3, "H318": 4, "H319": 2, "H330": 4, "H331": 3, "H332": 2, "H334": 3, "H335": 2, "H336": 2,
    "H340": 4, "H341": 3, "H350": 4, "H350i": 4, "H351": 3, "H360": 4, "H361": 3, "H370": 4, "H371": 3,
    "H372": 3, "H373": 2, "H400": 3, "H410": 3, "H411": 2, "H412": 2, "H413": 1, "H420": 2,
}

MARGIN_MM = 5.0
LOGO_HEIGHT_MM = 14.0
PICTOGRAM_SIZE_MM = 25.0
QR_SIZE_MM = 15.0


def _apply_html_font(item: GHSTextItem, point_size: Optional[int] = None) -> None:
    """setHtml 后应用字号（默认保留当前 family）。"""
    f = QFont(item.font())
    if point_size is not None:
        f.setPointSize(point_size)
    apply_text_item_font(item, f)


def _limit_h_p_codes(
    h_codes: List[str],
    p_codes: List[str],
    max_count: int = 5,
) -> Tuple[List[str], List[str]]:
    """H/P 代码按严重程度排序后取前 max_count 条"""
    h_sorted = sorted(
        h_codes,
        key=lambda c: (H_CODE_SEVERITY.get(c.upper(), 0), c),
        reverse=True,
    )
    p_sorted = sorted(p_codes, key=lambda c: (len(c), c))
    return h_sorted[:max_count], p_sorted[:max_count]


def _get_section_value(sections: Dict, section_id: str, label_keywords: List[str]) -> str:
    items = sections.get(section_id) or []
    for item in items:
        label = (item.get("label") or "").strip().replace("：", "").replace(":", "")
        for kw in label_keywords:
            if kw in label or label in kw:
                return (item.get("value") or "").strip()
    return ""


def _parse_ghs_pictograms(text: str) -> List[str]:
    codes = re.findall(r"\b(GHS\d{2})\b", str(text or ""), re.IGNORECASE)
    return list(dict.fromkeys(c.upper() for c in codes))


PICTOGRAM_GAP_MM = 2.0


def pictogram_step_px(mm_to_px: float) -> float:
    return (PICTOGRAM_SIZE_MM + PICTOGRAM_GAP_MM) * float(mm_to_px)


def sort_pictogram_items(items: List[GHSPictogramItem], horizontal: bool) -> List[GHSPictogramItem]:
    if horizontal:
        return sorted(items, key=lambda it: (round(float(it.pos().y()), 1), float(it.pos().x())))
    return sorted(items, key=lambda it: (round(float(it.pos().x()), 1), float(it.pos().y())))


def detect_pictogram_layout_axis(
    items: List[GHSPictogramItem],
    mm_to_px: float,
) -> Tuple[str, float]:
    """检测象形图排列轴向与步长。默认横向并排。"""
    default_step = pictogram_step_px(mm_to_px)
    if len(items) < 2:
        return "horizontal", default_step
    ordered = sort_pictogram_items(items, horizontal=True)
    a, b = ordered[0], ordered[1]
    dx = abs(float(b.pos().x()) - float(a.pos().x()))
    dy = abs(float(b.pos().y()) - float(a.pos().y()))
    if dx > dy and dx > 0.5:
        return "horizontal", dx
    if dy > 0.5:
        return "vertical", dy
    return "horizontal", default_step


def sync_pictogram_items_to_scene(
    scene: LabelScene,
    pictogram_codes: List[str],
    *,
    target_visible: bool = True,
) -> None:
    """按 MSDS 象形图代码同步场景图元，保留已有布局轴向（默认横向）。"""
    pictogram_items = [i for i in scene.items() if isinstance(i, GHSPictogramItem)]
    mm = scene.mm_to_px
    axis, step_px = detect_pictogram_layout_axis(pictogram_items, mm)
    horizontal = axis == "horizontal"
    pictogram_items = sort_pictogram_items(pictogram_items, horizontal)

    for idx, code in enumerate(pictogram_codes):
        if idx < len(pictogram_items):
            pictogram_items[idx].set_pictogram_code(code)
            pictogram_items[idx].setVisible(target_visible)

    if len(pictogram_items) > len(pictogram_codes):
        for item in pictogram_items[len(pictogram_codes):]:
            try:
                scene.removeItem(item)
            except Exception:
                pass
        pictogram_items = pictogram_items[: len(pictogram_codes)]

    n_existing = len(pictogram_items)
    if n_existing >= len(pictogram_codes):
        return

    w_mm, h_mm = scene.label_width_mm, scene.label_height_mm
    x_right = (w_mm - MARGIN_MM - PICTOGRAM_SIZE_MM) * mm
    default_step = pictogram_step_px(mm)

    if n_existing > 0:
        if horizontal:
            x_last = float(pictogram_items[-1].pos().x())
            y = float(pictogram_items[-1].pos().y())
            for idx in range(n_existing, len(pictogram_codes)):
                code = pictogram_codes[idx]
                x = x_last + step_px * (idx - (n_existing - 1))
                new_item = GHSPictogramItem(code)
                new_item.setPos(x, y)
                new_item.setVisible(target_visible)
                scene.addItem(new_item)
        else:
            x = float(pictogram_items[0].pos().x())
            y_last = float(pictogram_items[-1].pos().y())
            for idx in range(n_existing, len(pictogram_codes)):
                code = pictogram_codes[idx]
                y = y_last + step_px * (idx - (n_existing - 1))
                new_item = GHSPictogramItem(code)
                new_item.setPos(x, y)
                new_item.setVisible(target_visible)
                scene.addItem(new_item)
    else:
        n = len(pictogram_codes)
        step = default_step
        x_start = x_right - (n - 1) * step
        y = (h_mm * 0.35) * mm
        for idx, code in enumerate(pictogram_codes):
            new_item = GHSPictogramItem(code)
            new_item.setPos(x_start + idx * step, y)
            new_item.setVisible(target_visible)
            scene.addItem(new_item)


def _parse_h_codes(text: str) -> List[str]:
    codes = re.findall(r"\b(H\d{3}[A-Za-z]*)\b", str(text or ""))
    return list(dict.fromkeys(c.upper() for c in codes))


def _parse_p_codes(text: str) -> List[str]:
    codes = re.findall(r"\b(P\d{3}(?:\+\d+)*(?:[A-Za-z]*)?)\b", str(text or ""))
    return list(dict.fromkeys(c.upper() for c in codes))


# 项名称前缀（【】格式，用于 _format_labeled_html）
ROLE_LABELS: Dict[str, str] = {
    "product_name": "【产品名称】",
    "ingredient_info": "【主要成分】",
    "signal_word": "【信号词】",
    "shelf_life": "【保质期】",
    "h_statement": "【危险说明】",
    "p_statement": "【防范说明】",
    "storage": "【储存】",
    "disposal": "【废弃处置前应参阅法规】",
    "net_weight": "【净重】",
    "gross_weight": "【毛重】",
    "production_date": "【生产日期】",
    "production_batch": "【生产批号】",
    "supplier_info": "【供应商信息】",
}


# 可在文本框设置中编辑正文的 role（含 MSDS 绑定项与自由文本）
TEXT_CONTENT_ROLES = set(ROLE_LABELS.keys()) | {"free_text"}

# 与项显示面板联动：写入 form_data 顶层的字段
FORM_DATA_OVERRIDE_KEYS = {
    "net_weight", "gross_weight", "production_date", "production_batch",
    "shelf_life", "productName",
}

DEFAULT_SHELF_LIFE = "一年"

# 「当前标签」同步时始终从 MSDS 刷新的字段（忽略 _custom_content）
MSDS_AUTO_SYNC_ROLES = frozenset({
    "product_name",
    "ingredient_info",
    "signal_word",
    "h_statement",
    "p_statement",
    "storage",
    "disposal",
    "supplier_info",
})


def strip_role_label_prefix(role: str, plain_text: str) -> str:
    """从画布纯文本中去掉【项名称】前缀，得到可编辑正文。"""
    text = (plain_text or "").strip()
    if not text or role == "free_text":
        return text
    label = ROLE_LABELS.get(role, "")
    if label and text.startswith(label):
        return text[len(label):].lstrip()
    return text


def extract_body_text_from_item(item: Any) -> str:
    """读取图元当前正文（优先用户自定义，否则从画布文本剥离标签前缀）。"""
    custom = getattr(item, "_custom_content", None)
    if custom is not None:
        return str(custom)
    role = getattr(item, "role", "") or ""
    return strip_role_label_prefix(role, item.toPlainText() or "")


def apply_display_content_to_item(item: Any, text: str) -> None:
    """将用户编辑的正文写回图元（HTML/纯文本），并同步部分 form_data 字段。"""
    role = getattr(item, "role", "") or ""
    scene = item.scene()
    body = text or ""
    if role == "free_text":
        item.setPlainText(body)
    elif role in ROLE_LABELS:
        refresh_labeled_item_html(item, body, scene)
    if scene is not None and hasattr(scene, "_form_data"):
        fd = scene._form_data
        if role in ("net_weight", "gross_weight", "production_date", "production_batch", "shelf_life"):
            fd[role] = body
        elif role == "product_name":
            fd["productName"] = body


def effective_show_role_label(item: Any, scene: Any = None) -> bool:
    """全局 show_field_names 与单项 _show_role_label 的 AND 结果。"""
    if scene is None:
        try:
            scene = item.scene()
        except Exception:
            scene = None
    if scene is not None and not getattr(scene, "show_field_names", True):
        return False
    return getattr(item, "_show_role_label", True)


def _format_labeled_html(role: str, content: str, show_label: bool = True) -> str:
    """格式为 <b>【项名称】</b>内容；隐藏时用透明占位保留宽度。"""
    body = (content or "").replace("\n", "<br>")
    label = ROLE_LABELS.get(role, "")
    if not label:
        return body
    if show_label:
        return f'<b>{label}</b>{body}'
    return f'<b><span style="color: transparent;">{label}</span></b>{body}'


def refresh_labeled_item_html(item: GHSTextItem, body: str, scene: Any = None) -> None:
    """按 effective_show_role_label 刷新带项名称前缀的 HTML。"""
    role = getattr(item, "role", "") or ""
    if role == "free_text":
        item.setPlainText(body or "")
        return
    if scene is None:
        scene = item.scene()
    show = effective_show_role_label(item, scene)
    item.setHtml(_format_labeled_html(role, body or "", show_label=show))


def get_display_value_for_role(form_data: Dict[str, Any], role: str) -> str:
    """按 role 从 form_data 取显示用纯文本，供 Canvas 刷新「显示项字段名」时使用。"""
    sections = form_data.get("sections") or {}
    if role == "product_name":
        return form_data.get("productName") or _get_section_value(sections, "section1", ["产品名称"]) or "产品名称"
    if role == "signal_word":
        w = _get_section_value(sections, "section2", ["信号词"]) or "警告"
        return w if w in ("危险", "警告") else "警告"
    if role == "ingredient_info":
        manager_ings = form_data.get("ingredients") or []
        if manager_ings:
            ingredients = manager_ings
        else:
            ingredients = _get_ingredients_from_section3(sections)
        return _format_ingredient_summary(ingredients) or ""
    if role == "h_statement":
        try:
            from .hp_text_resolver import resolve_h_code
        except ImportError:
            resolve_h_code = lambda x: x
        h_text = _get_section_value(sections, "section2", ["危险性说明"])
        h_codes = _parse_h_codes(h_text)
        h_top5, _ = _limit_h_p_codes(h_codes, [], 5)
        h_lines = h_top5 if h_top5 else ["H302"]
        return "\n".join(resolve_h_code(h) for h in h_lines)
    if role == "p_statement":
        p_text = _get_section_value(sections, "section2", ["防范说明"])
        p_codes = _parse_p_codes(p_text)
        _, p_top5 = _limit_h_p_codes([], p_codes, 5)
        p_lines = p_top5 if p_top5 else ["P264"]
        # 使用 format_p_statements 按类别分组显示
        try:
            from src.auto_fill import format_p_statements
            return format_p_statements(p_lines)
        except Exception:
            # 回退到原来的方式
            try:
                from .hp_text_resolver import resolve_p_code
            except ImportError:
                resolve_p_code = lambda x: x
            return "\n".join(resolve_p_code(p) for p in p_lines)
    if role == "storage":
        return _get_section_value(sections, "section7", ["储存", "储存条件", "储存注意事项"]) or ""
    if role == "disposal":
        return _get_section_value(sections, "section13", ["废弃处置前应参阅法规"]) or ""
    if role == "net_weight":
        return form_data.get("net_weight") or ""
    if role == "gross_weight":
        return form_data.get("gross_weight") or ""
    if role == "production_date":
        return form_data.get("production_date") or ""
    if role == "production_batch":
        return form_data.get("production_batch") or ""
    if role == "shelf_life":
        return (form_data.get("shelf_life") or "").strip() or DEFAULT_SHELF_LIFE
    if role == "supplier_info":
        company = _get_section_value(sections, "section1", ["公司", "公司名称"])
        address = _get_section_value(sections, "section1", ["地址"])
        phone = _get_section_value(sections, "section1", ["电话", "应急咨询电话", "紧急联络信息", "紧急电话", "应急电话"])
        email = _get_section_value(sections, "section1", ["Email", "邮箱"])
        parts = [x for x in [company, address, phone, email] if x]
        return "\n".join(parts) if parts else ""
    return ""


# 旧模板可能缺失的文本 role（加载模板后自动补全）
ENSURE_TEXT_ROLES_AFTER_TEMPLATE: Tuple[str, ...] = ("production_batch", "shelf_life")


def _scene_text_roles(scene: LabelScene) -> set:
    roles: set = set()
    for item in scene.items():
        if isinstance(item, GHSTextItem):
            roles.add(item.role or "")
    return roles


def _add_text_item_at(
    scene: LabelScene,
    form_data: Dict[str, Any],
    role: str,
    pos_x: float,
    pos_y: float,
) -> GHSTextItem:
    body = get_display_value_for_role(form_data, role)
    item = GHSTextItem(role=role)
    refresh_labeled_item_html(item, body, scene)
    _apply_html_font(item, 8)
    item.setPos(pos_x, pos_y)
    scene.addItem(item)
    return item


def ensure_missing_text_roles(
    scene: LabelScene,
    form_data: Optional[Dict[str, Any]] = None,
    roles: Optional[Tuple[str, ...]] = None,
) -> List[GHSTextItem]:
    """模板加载后补全画布缺失的标准文本图元（如生产批号）。"""
    roles = roles or ENSURE_TEXT_ROLES_AFTER_TEMPLATE
    fd = form_data if form_data is not None else getattr(scene, "_form_data", None) or {}
    existing = _scene_text_roles(scene)
    mm = scene.mm_to_px
    created: List[GHSTextItem] = []

    for role in roles:
        if role in existing or role not in ROLE_LABELS:
            continue
        pos_x = MARGIN_MM * mm
        pos_y = MARGIN_MM * mm

        if role == "production_batch":
            pd_item: Optional[GHSTextItem] = None
            for item in scene.items():
                if isinstance(item, GHSTextItem) and item.role == "production_date":
                    pd_item = item
                    break
            if pd_item is not None:
                pos_x = pd_item.pos().x() + pd_item.boundingRect().width() + 4 * mm
                pos_y = pd_item.pos().y()
            else:
                anchor: Optional[GHSTextItem] = None
                for item in scene.items():
                    if isinstance(item, GHSTextItem) and item.role == "gross_weight":
                        anchor = item
                        break
                if anchor is not None:
                    pos_y = anchor.pos().y() + 14
                else:
                    for item in scene.items():
                        if isinstance(item, GHSTextItem) and item.role == "net_weight":
                            pos_y = item.pos().y() + 14
                            break

        elif role == "shelf_life":
            sig_item: Optional[GHSTextItem] = None
            for item in scene.items():
                if isinstance(item, GHSTextItem) and item.role == "signal_word":
                    sig_item = item
                    break
            if sig_item is not None:
                pos_x = sig_item.pos().x() + sig_item.boundingRect().width() + 4 * mm
                pos_y = sig_item.pos().y()
            else:
                for item in scene.items():
                    if isinstance(item, GHSTextItem) and item.role == "ingredient_info":
                        pos_y = item.pos().y() + 14
                        break
                else:
                    pos_y = MARGIN_MM * mm + 18

        created.append(_add_text_item_at(scene, fd, role, pos_x, pos_y))

    return created


def _get_ingredients_from_section3(sections: Dict) -> List[Dict]:
    """从 MSDS 第三部分（section3）解析组分/成分信息。
    section3 的 collect_section_data 返回 [{"label": "成分行", "value": "中文名\t英文名\tCAS\t浓度"}, ...]"""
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
            out.append({
                "chinese_name": chinese,
                "english_name": english,
                "cas": cas,
                "concentration": conc,
            })
    return out


def _format_ingredient_summary(ingredients: List[Dict]) -> str:
    parts = []
    for ing in (ingredients or [])[:5]:
        name = (
            ing.get("chinese_name")
            or ing.get("english_name")
            or ing.get("cas")
            or ing.get("cas_number")
            or ""
        )
        name = str(name).strip()
        conc = (ing.get("concentration") or "0").replace("%", "").strip()
        if name:
            parts.append(f"{name} {conc}%")
    return " ".join(parts)


def apply_default_layout(scene: LabelScene, form_data: Dict[str, Any]) -> None:
    """按 GB 15258 规则放置所有元素"""
    scene.clear()
    show_label = getattr(scene, "show_field_names", True)
    mm = scene.mm_to_px
    w_mm = scene.label_width_mm
    h_mm = scene.label_height_mm

    sections = form_data.get("sections") or {}
    product_name = form_data.get("productName") or _get_section_value(sections, "section1", ["产品名称"]) or "产品名称"
    signal_word = _get_section_value(sections, "section2", ["信号词"]) or "警告"
    if signal_word not in ("危险", "警告"):
        signal_word = "警告"

    ghs_text = _get_section_value(sections, "section2", ["GHS象形图"])
    pictogram_codes = _parse_ghs_pictograms(ghs_text)
    if not pictogram_codes:
        pictogram_codes = ["GHS07"]

    h_text = _get_section_value(sections, "section2", ["危险性说明"])
    p_text = _get_section_value(sections, "section2", ["防范说明"])
    h_codes = _parse_h_codes(h_text)
    p_codes = _parse_p_codes(p_text)
    h_top5, p_top5 = _limit_h_p_codes(h_codes, p_codes, 5)

    company = _get_section_value(sections, "section1", ["公司", "公司名称"])
    address = _get_section_value(sections, "section1", ["地址"])
    phone = _get_section_value(sections, "section1", ["电话", "应急咨询电话", "紧急联络信息", "紧急电话", "应急电话"])
    email = _get_section_value(sections, "section1", ["Email", "邮箱"])
    supplier_lines = [x for x in [company, address, phone, email] if x]

    logo_path = form_data.get("logo_path") or ""

    # 边框（默认满画布，可经「边框设置」缩小并居中）
    border = GHSBorderItem(
        QRectF(0, 0, w_mm * mm, h_mm * mm),
        content_width_mm=w_mm,
        content_height_mm=h_mm,
    )
    scene.addItem(border)
    border.setZValue(-100)
    border.apply_centered_on_scene(scene)

    from .border_layout import border_content_rect_mm, CONTENT_PADDING_MM
    bx, by, bw_mm, bh_mm = border_content_rect_mm(scene)
    pad = CONTENT_PADDING_MM
    left_px = (bx + pad) * mm
    top_px = (by + pad) * mm
    text_width = (bw_mm - 2 * pad) * mm

    # Logo 右上
    if logo_path and Path(logo_path).exists():
        logo = GHSLogoItem()
        logo.set_logo_path(logo_path)
        x = (bx + bw_mm - pad - 40) * mm
        y = top_px
        logo.setPos(x, y)
        scene.addItem(logo)

    # 产品名称 左上
    name_item = GHSTextItem(role="product_name")
    name_item.setHtml(_format_labeled_html("product_name", product_name, show_label=show_label))
    _apply_html_font(name_item)
    name_item.setPos(left_px, top_px)
    scene.addItem(name_item)

    # 主要成分信息 产品名称下方：优先使用 section3，兼容 form_data["ingredients"]
    ingredients = _get_ingredients_from_section3(sections)
    if not ingredients:
        ingredients = form_data.get("ingredients") or []
    ingredient_summary = _format_ingredient_summary(ingredients)
    name_y = top_px + 18
    if ingredient_summary:
        ing_item = GHSTextItem(role="ingredient_info")
        ing_item.setHtml(_format_labeled_html("ingredient_info", ingredient_summary, show_label=show_label))
        _apply_html_font(ing_item, 8)
        ing_item.setPos(left_px, name_y)
        scene.addItem(ing_item)
        name_y += 14

    # 信号词 + 保质期（同一行并排）
    shelf_life = get_display_value_for_role(form_data, "shelf_life")
    sig_item = GHSTextItem(role="signal_word")
    sig_item.setHtml(_format_labeled_html("signal_word", signal_word, show_label=show_label))
    sl_item = GHSTextItem(role="shelf_life")
    sl_item.setHtml(_format_labeled_html("shelf_life", shelf_life, show_label=show_label))
    row_y = name_y
    sig_item.setPos(left_px, row_y)
    scene.addItem(sig_item)
    sl_item.setPos(left_px, row_y)
    scene.addItem(sl_item)
    gap_px = 4 * mm
    sl_item.setPos(left_px + sig_item.boundingRect().width() + gap_px, row_y)
    row_h = max(sig_item.boundingRect().height(), sl_item.boundingRect().height())
    name_y = row_y + row_h + 4

    # 象形图 右侧（多图横向并排）
    content_top = name_y + 28 if ingredient_summary else top_px + 50
    pic_y = content_top + (LOGO_HEIGHT_MM + 2) * mm
    step = pictogram_step_px(mm)
    codes = pictogram_codes[:5]
    n = len(codes)
    x_right = (bx + bw_mm - pad - PICTOGRAM_SIZE_MM) * mm
    x_start = x_right - (n - 1) * step if n > 1 else x_right
    for idx, code in enumerate(codes):
        pic = GHSPictogramItem(code)
        pic.setPos(x_start + idx * step, pic_y)
        scene.addItem(pic)

    # H 说明 左侧（单块，全文，宽度自适应）
    h_y = content_top + 5
    h_lines = h_top5 if h_top5 else ["H302"]
    h_text = "\n".join(resolve_h_code(h) for h in h_lines)
    h_item = GHSTextItem(role="h_statement")
    h_item.setHtml(_format_labeled_html("h_statement", h_text, show_label=show_label))
    h_item.setTextWidth(text_width)
    h_item.setPos(left_px, h_y)
    scene.addItem(h_item)
    h_y += h_item.boundingRect().height() + 8

    # P 说明 左侧（单块，全文，宽度自适应）
    p_lines = p_top5 if p_top5 else ["P264"]
    # 使用 format_p_statements 按类别分组显示
    try:
        from src.auto_fill import format_p_statements
        p_text = format_p_statements(p_lines)
    except Exception:
        # 回退到原来的方式
        p_text = "\n".join(resolve_p_code(p) for p in p_lines)
    p_item = GHSTextItem(role="p_statement")
    p_item.setHtml(_format_labeled_html("p_statement", p_text, show_label=show_label))
    p_item.setTextWidth(text_width)
    p_item.setPos(left_px, h_y)
    scene.addItem(p_item)
    p_y = h_y + p_item.boundingRect().height() + 8

    # 储存、废弃处置（自动获取 MSDS）
    storage_text = _get_section_value(sections, "section7", ["储存", "储存条件", "储存注意事项"])
    disposal_text = _get_section_value(sections, "section13", ["废弃处置前应参阅法规"])
    net_weight = form_data.get("net_weight") or ""
    gross_weight = form_data.get("gross_weight") or ""
    production_date = form_data.get("production_date") or ""
    production_batch = form_data.get("production_batch") or ""

    storage_item = GHSTextItem(role="storage")
    storage_item.setHtml(_format_labeled_html("storage", storage_text or "", show_label=show_label))
    _apply_html_font(storage_item, 8)
    storage_item.setTextWidth(text_width)
    storage_item.setPos(left_px, p_y)
    scene.addItem(storage_item)
    p_y += storage_item.boundingRect().height() + 4

    disposal_item = GHSTextItem(role="disposal")
    disposal_item.setHtml(_format_labeled_html("disposal", disposal_text or "", show_label=show_label))
    _apply_html_font(disposal_item, 8)
    disposal_item.setTextWidth(text_width)
    disposal_item.setPos(left_px, p_y)
    scene.addItem(disposal_item)
    p_y += disposal_item.boundingRect().height() + 4

    # 净重、毛重、生产日期（始终创建，勾选显示）
    nw_item = GHSTextItem(role="net_weight")
    nw_item.setHtml(_format_labeled_html("net_weight", net_weight, show_label=show_label))
    _apply_html_font(nw_item, 8)
    nw_item.setPos(left_px, p_y)
    scene.addItem(nw_item)
    p_y += 14

    gw_item = GHSTextItem(role="gross_weight")
    gw_item.setHtml(_format_labeled_html("gross_weight", gross_weight, show_label=show_label))
    _apply_html_font(gw_item, 8)
    gw_item.setPos(left_px, p_y)
    scene.addItem(gw_item)
    p_y += 14

    pd_item = GHSTextItem(role="production_date")
    pd_item.setHtml(_format_labeled_html("production_date", production_date, show_label=show_label))
    _apply_html_font(pd_item, 8)
    pb_item = GHSTextItem(role="production_batch")
    pb_item.setHtml(_format_labeled_html("production_batch", production_batch, show_label=show_label))
    _apply_html_font(pb_item, 8)
    row_y = p_y
    pd_item.setPos(left_px, row_y)
    scene.addItem(pd_item)
    pb_item.setPos(left_px, row_y)
    scene.addItem(pb_item)
    gap_px = 4 * mm
    pb_item.setPos(left_px + pd_item.boundingRect().width() + gap_px, row_y)
    row_h = max(pd_item.boundingRect().height(), pb_item.boundingRect().height())
    p_y = row_y + row_h + 4

    # 二维码 右下（留足边距确保完整显示）
    qr = GHSQRCodeItem()
    qr_inset_mm = MARGIN_MM + 2.0  # 多留 2mm 避免被裁切
    qr.setPos(
        (bx + bw_mm - pad - qr_inset_mm - qr.qr_size_mm) * mm,
        (by + bh_mm - pad - qr_inset_mm - qr.qr_size_mm) * mm,
    )
    scene.addItem(qr)

    # 供应商信息 最下方（行间距与危险说明、防范说明一致）
    if supplier_lines:
        supp = GHSTextItem(role="supplier_info")
        supp.setHtml(_format_labeled_html("supplier_info", "\n".join(supplier_lines), show_label=show_label))
        _apply_html_font(supp, 8)
        supp.setTextWidth(text_width)
        supp.setPos(left_px, (by + bh_mm - pad - 25) * mm)
        scene.addItem(supp)

    from .border_layout import reflow_scene_after_border_change
    reflow_scene_after_border_change(scene, reflow_text_widths=True)
