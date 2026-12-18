# -*- coding: utf-8 -*-
"""把西班牙语 ADR 2025 Table A（BOE XLS）翻译为英语/中文。

数据源：
- tabla_a_adr_2025_boe.xls（西班牙语官方表）
- chemical_database/adr_table_a_2025.json（ADR 2025 英文 PDF 解析结果，用于英文名称）
- chemical_database/gb12268_2025.json（中文名称参照）
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "chemical_database"
SPANISH_XLS = Path(r"C:\Users\kenyd\Downloads\tabla_a_adr_2025_boe.xls")

# (canonical key, Spanish header, English header, Chinese header)
COLUMNS = [
    ("un", "N.º ONU (1)", "UN No. (1)", "UN编号 (1)"),
    ("name", "Nombre y descripción (2)", "Name and description (2)", "名称和描述 (2)"),
    ("class", "Clase (3a)", "Class (3a)", "类别 (3a)"),
    ("class_code", "Código de clasificación (3b)", "Classification code (3b)", "分类代码 (3b)"),
    ("packing_group", "Grupo de embalaje (4)", "Packing group (4)", "包装类别 (4)"),
    ("labels", "Etiquetas (5)", "Labels (5)", "标签 (5)"),
    ("special_prov", "Disposiciones especiales (6)", "Special provisions (6)", "特殊规定 (6)"),
    ("limited_qty", "Cantidades limitadas (7a)", "Limited quantities (7a)", "有限数量 (7a)"),
    ("excepted_qty", "Cantidades exceptuadas (7b)", "Excepted quantities (7b)", "例外数量 (7b)"),
    ("packing_inst", "Instrucciones de embalaje (8)", "Packing instructions (8)", "包装说明 (8)"),
    ("special_packing", "Disposiciones especiales de embalaje (9a)", "Special packing provisions (9a)", "特殊包装规定 (9a)"),
    ("mixed_packing", "Disposiciones para el embalaje en común (9b)", "Mixed packing provisions (9b)", "混合包装规定 (9b)"),
    ("portable_tank", "Cisternas portátiles y contenedores para granel - Instrucciones (10)", "Portable tank and bulk container instructions (10)", "便携式罐体和散装容器说明 (10)"),
    ("portable_tank_special", "Cisternas portátiles y contenedores para granel - Disposiciones especiales (11)", "Portable tank and bulk container special provisions (11)", "便携式罐体和散装容器特殊规定 (11)"),
    ("adr_tank", "Cisternas ADR - Código (12)", "ADR tank code (12)", "ADR罐体代码 (12)"),
    ("adr_tank_special", "Cisternas ADR - Disposiciones especiales (13)", "ADR tank special provisions (13)", "ADR罐体特殊规定 (13)"),
    ("tank_vehicle", "Vehículos para transporte en cisternas (14)", "Vehicle for tank carriage (14)", "罐式运输车辆 (14)"),
    ("transport_category", "Categoría de transporte (Código de restricción en túneles) (15)", "Transport category (tunnel restriction code) (15)", "运输类别 (隧道限制代码) (15)"),
    ("transport_packages", "Disposiciones especiales de transporte - Bultos (16)", "Special provisions for carriage - Packages (16)", "运输特殊规定 - 包件 (16)"),
    ("transport_bulk", "Disposiciones especiales de transporte - Granel (17)", "Special provisions for carriage - Bulk (17)", "运输特殊规定 - 散装 (17)"),
    ("loading", "Disposiciones especiales de transporte - Carga, descarga y manipulado (18)", "Special provisions for carriage - Loading, unloading and handling (18)", "运输特殊规定 - 装载、卸货和搬运 (18)"),
    ("operation", "Disposiciones especiales de transporte - Explotación (19)", "Special provisions for carriage - Operation (19)", "运输特殊规定 - 操作 (19)"),
    ("hazard_id", "Número de identificación de peligro (20)", "Hazard identification No. (20)", "危险性识别号 (20)"),
]

VALUE_TRANSLATIONS = {
    "NO ESTA SOMETIDO AL ADR": ("NOT SUBJECT TO ADR", "不受 ADR 约束"),
    "TRANSPORTE PROHIBIDO": ("CARRIAGE PROHIBITED", "禁止运输"),
    "NO ESTÁ SOMETIDO AL ADR": ("NOT SUBJECT TO ADR", "不受 ADR 约束"),
}


def clean(v: Any) -> str:
    if v is None:
        return ""
    try:
        if pd.isna(v):
            return ""
    except Exception:
        pass
    return re.sub(r"\s+", " ", str(v)).strip()


def translate_value(value: str, lang: str) -> str:
    v = clean(value)
    if v.upper() in VALUE_TRANSLATIONS:
        en, zh = VALUE_TRANSLATIONS[v.upper()]
        return en if lang == "en" else zh
    if lang == "en":
        v = re.sub(r"\s+o\s+", " or ", v, flags=re.I)
    elif lang == "zh":
        v = re.sub(r"\s+o\s+", " 或 ", v, flags=re.I)
        v = v.replace("NO ESTA SOMETIDO AL ADR", "不受 ADR 约束").replace("TRANSPORTE PROHIBIDO", "禁止运输")
    return v


def _gb_by_un() -> Dict[str, List[Dict[str, Any]]]:
    rows = json.loads((DB / "gb12268_2025.json").read_text(encoding="utf-8")).get("rows") or []
    out: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        out.setdefault(str(r.get("un") or "").zfill(4), []).append(r)
    return out


def _zh_name(un: str, class_value: str, class_code: str, gb: Dict[str, List[Dict[str, Any]]]) -> str:
    candidates = gb.get(un) or []
    if not candidates:
        return ""
    for c in candidates:
        if str(c.get("class") or "") in (class_code, class_value):
            return str(c.get("name_cn") or "")
    return str(candidates[0].get("name_cn") or "")


def build() -> List[Dict[str, Any]]:
    raw = pd.read_excel(SPANISH_XLS, sheet_name="ADR 2025", header=None).iloc[4:].copy()
    for i in range(raw.shape[1]):
        raw[i] = raw[i].map(clean)
    raw[0] = raw[0].str.zfill(4)
    en_rows = json.loads((DB / "adr_table_a_2025.json").read_text(encoding="utf-8")).get("rows") or []
    if len(en_rows) != len(raw):
        raise RuntimeError(f"英文 ADR 行数 {len(en_rows)} 与西班牙 XLS {len(raw)} 不一致")
    gb = _gb_by_un()
    out: List[Dict[str, Any]] = []
    for idx, (_, row) in enumerate(raw.iterrows()):
        un = clean(row[0])
        if not re.fullmatch(r"\d{4}", un):
            continue
        en = en_rows[idx] if idx < len(en_rows) else {}
        name_es = clean(row[1])
        name_en = clean(en.get("name_desc") or en.get("name_en") or "")
        class_value = clean(row[2])
        class_code = clean(row[3])
        rec: Dict[str, Any] = {
            "un": un, "name_es": name_es, "name_en": name_en,
            "name_zh": _zh_name(un, class_value, class_code, gb),
        }
        for col_idx, (key, _es, _en, _zh) in enumerate(COLUMNS):
            if key in ("un", "name"):
                continue
            value = clean(row[col_idx])
            rec[key] = translate_value(value, "en") if False else value
        # 西班牙语中的文字值额外保存为英语/中文翻译列。
        rec["_es_values"] = {key: clean(row[i]) for i, (key, _e, _en, _zh) in enumerate(COLUMNS)}
        out.append(rec)
    return out


def main() -> int:
    rows = build()
    payload = {
        "source": "BOE España ADR 2025 Table A（西班牙语官方 XLS）；英文名称来自 ADR 2025 English Vol. I PDF；中文名称参照 GB 12268-2025。",
        "version": "ADR 2025",
        "note": "UN/类别/代码/数量等字段保留西语原表；名称提供西/英/中三列。文字值如 NOT SUBJECT TO ADR / CARRIAGE PROHIBITED 提供翻译。",
        "rows": rows,
    }
    (DB / "adr_table_a_2025_trilingual.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # 同步中文名称到 transport_modes/adr.json，便于 ADR 模式按中文名查询。
    mode_path = DB / "transport_modes" / "adr.json"
    if mode_path.exists():
        mode = json.loads(mode_path.read_text(encoding="utf-8"))
        by_idx = rows
        mode_rows = mode.get("rows") or []
        if len(mode_rows) == len(by_idx):
            for mrow, trow in zip(mode_rows, by_idx):
                mrow["name_cn"] = trow.get("name_zh") or mrow.get("name_cn") or ""
                mrow["name_es"] = trow.get("name_es") or ""
        mode["checksum"] = hashlib.sha256(
            json.dumps({k: v for k, v in mode.items() if k != "checksum"}, ensure_ascii=False, indent=2).encode("utf-8")
        ).hexdigest()
        mode_path.write_text(json.dumps(mode, ensure_ascii=False, indent=2), encoding="utf-8")

    # Excel：英语、中文、三语名称对照三个 sheet。
    en_rows = []
    zh_rows = []
    tri_rows = []
    for r in rows:
        en = {"UN No.": r["un"], "Name and description": r["name_en"]}
        zh = {"UN编号": r["un"], "名称和描述": r["name_zh"]}
        tri = {"UN No.": r["un"], "Name (ES)": r["name_es"], "Name (EN)": r["name_en"], "Name (ZH)": r["name_zh"]}
        for key, es_header, en_header, zh_header in COLUMNS[2:]:
            en[en_header] = translate_value(r.get(key, ""), "en")
            zh[zh_header] = translate_value(r.get(key, ""), "zh")
            tri[en_header] = translate_value(r.get(key, ""), "en")
        en_rows.append(en)
        zh_rows.append(zh)
        tri_rows.append(tri)
    with pd.ExcelWriter(DB / "adr_table_a_2025_trilingual.xlsx", engine="openpyxl") as writer:
        pd.DataFrame(en_rows).to_excel(writer, sheet_name="ADR 2025 EN", index=False)
        pd.DataFrame(zh_rows).to_excel(writer, sheet_name="ADR 2025 ZH", index=False)
        pd.DataFrame(tri_rows).to_excel(writer, sheet_name="ADR 2025 ES-EN-ZH", index=False)
    print("rows", len(rows), "zh names", sum(1 for r in rows if r["name_zh"]))
    print("written", DB / "adr_table_a_2025_trilingual.json")
    print("written", DB / "adr_table_a_2025_trilingual.xlsx")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
