# -*- coding: utf-8 -*-
"""
客户交付包：封面清单 PDF 与 ZIP 打包。
"""

from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple

if TYPE_CHECKING:
    from src.batch_document_export import BatchExportOptions, ProductExportItem

_TYPE_LABELS = {
    "msds": "MSDS",
    "tds": "TDS",
    "ghs": "GHS",
}


def _active_type_columns(options: "BatchExportOptions") -> List[Tuple[str, str]]:
    cols: List[Tuple[str, str]] = []
    if options.include_msds:
        cols.append(("msds", _TYPE_LABELS["msds"]))
    if options.include_tds:
        cols.append(("tds", _TYPE_LABELS["tds"]))
    if options.include_ghs:
        cols.append(("ghs", _TYPE_LABELS["ghs"]))
    return cols


def _cell_for_type(item: "ProductExportItem", type_key: str) -> str:
    if type_key in item.files:
        return item.files[type_key].name
    if type_key in item.errors:
        return f"失败: {item.errors[type_key]}"
    if type_key in item.skipped:
        return f"— ({item.skipped[type_key]})"
    return "—"


def build_manifest_pdf(
    items: List["ProductExportItem"],
    options: "BatchExportOptions",
    output_path: Path,
) -> Path:
    """生成与勾选类型一致的封面清单 PDF。"""
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import cm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ImportError as e:
        raise RuntimeError("请先安装 reportlab") from e

    from src.pdf_chinese_fonts import register_reportlab_chinese_fonts

    output_path = Path(output_path)
    font_name, _ = register_reportlab_chinese_fonts()
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ManifestTitle",
        parent=styles["Heading1"],
        fontName=font_name,
        fontSize=16,
        alignment=1,
        spaceAfter=12,
    )
    normal = ParagraphStyle(
        "ManifestNormal",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=9,
    )

    type_cols = _active_type_columns(options)
    headers = ["序号", "公司名称", "产品ID", "产品名称", "版本", "修订日期"] + [label for _, label in type_cols]

    data: List[List] = [[Paragraph(h, normal) for h in headers]]
    for idx, item in enumerate(items, start=1):
        row = [
            Paragraph(str(idx), normal),
            Paragraph(item.company or "—", normal),
            Paragraph(item.product_id or "—", normal),
            Paragraph(item.product or "—", normal),
            Paragraph(item.version or "—", normal),
            Paragraph(item.revision or "—", normal),
        ]
        for key, _ in type_cols:
            row.append(Paragraph(_cell_for_type(item, key), normal))
        data.append(row)

    counts = _summary_counts(items, options)
    summary_lines = [
        f"产品数: {len(items)}",
    ]
    for key, label in type_cols:
        c = counts.get(key, {})
        summary_lines.append(
            f"{label}: 成功 {c.get('ok', 0)} / 跳过 {c.get('skipped', 0)} / 失败 {c.get('failed', 0)}"
        )

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=landscape(A4),
        leftMargin=1.5 * cm,
        rightMargin=1.5 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
    )
    story = [
        Paragraph("客户交付包封面清单", title_style),
        Paragraph(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}", normal),
        Spacer(1, 0.4 * cm),
    ]

    col_count = len(headers)
    col_width = doc.width / max(col_count, 1)
    table = Table(data, colWidths=[col_width] * col_count, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")),
                ("FONTNAME", (0, 0), (-1, -1), font_name),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ]
        )
    )
    story.append(table)
    story.append(Spacer(1, 0.6 * cm))
    for line in summary_lines:
        story.append(Paragraph(line, normal))

    doc.build(story)
    return output_path


def _summary_counts(
    items: List["ProductExportItem"],
    options: "BatchExportOptions",
) -> Dict[str, Dict[str, int]]:
    result: Dict[str, Dict[str, int]] = {}
    for key, _ in _active_type_columns(options):
        result[key] = {"ok": 0, "skipped": 0, "failed": 0}
    for item in items:
        for key in result:
            if key in item.files:
                result[key]["ok"] += 1
            elif key in item.errors:
                result[key]["failed"] += 1
            elif key in item.skipped:
                result[key]["skipped"] += 1
    return result


def pack_as_zip(folder: Path, zip_base: Optional[Path] = None) -> Path:
    """将交付包文件夹打包为 ZIP，返回 ZIP 路径。"""
    folder = Path(folder)
    if zip_base is None:
        zip_base = folder.parent / folder.name
    else:
        zip_base = Path(zip_base)
    archive = shutil.make_archive(str(zip_base), "zip", root_dir=str(folder))
    return Path(archive)


def finalize_delivery_package(
    root: Path,
    items: List["ProductExportItem"],
    options: "BatchExportOptions",
) -> List[Path]:
    """写入封面清单并按需打包 ZIP。"""
    extra: List[Path] = []
    if options.include_manifest:
        manifest = build_manifest_pdf(items, options, root / "封面清单.pdf")
        extra.append(manifest)

    if options.delivery_mode == "zip":
        zip_path = pack_as_zip(root)
        extra.append(zip_path)

    return extra
