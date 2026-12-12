# -*- coding: utf-8 -*-
"""
MSDS / TDS 批量导出与客户交付包核心服务。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Literal, Optional, Set, Tuple

from src.msds_database import MSDSDatabase, record_to_form_data as msds_record_to_form_data
from src.msds_filename_helper import get_msds_filename, get_tds_filename
from src.tds_database import TDSDatabase, record_to_form_data as tds_record_to_form_data

ProgressCallback = Optional[Callable[[int, int, str], None]]

KeyDict = Dict[str, str]
SourceType = Literal["msds", "tds"]
DeliveryMode = Literal["files", "zip"]


def _sanitize_dirname(s: str) -> str:
    return re.sub(r'[<>:"/\\|?*]', "_", (s or "").strip()) or "未命名"


def _normalize_date(s: str) -> str:
    return (s or "").strip().replace("-", "").replace("/", "")


def _date_in_range(revision: str, date_from: Optional[str], date_to: Optional[str]) -> bool:
    d = _normalize_date(revision)
    if not d:
        return True
    df = _normalize_date(date_from or "")
    dt = _normalize_date(date_to or "")
    if df and d < df:
        return False
    if dt and d > dt:
        return False
    return True


def _make_ghs_filename(product_name: str, version: str, date_str: Optional[str] = None) -> str:
    ds = date_str or datetime.now().strftime("%Y%m%d")
    p = _sanitize_dirname(product_name)
    v = _sanitize_dirname(version)
    return f"{p}_{v}_GHS标签_{ds}.pdf"


def _unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    stem, suffix = path.stem, path.suffix
    n = 2
    while True:
        candidate = path.with_name(f"{stem}_{n}{suffix}")
        if not candidate.exists():
            return candidate
        n += 1


@dataclass
class ExportRecordKey:
    company: str
    product: str
    version: str
    revision: str
    source: SourceType = "msds"
    product_id: str = ""

    @classmethod
    def from_dict(cls, d: KeyDict, default_source: SourceType = "msds") -> "ExportRecordKey":
        return cls(
            company=(d.get("company") or "").strip(),
            product=(d.get("product") or "").strip(),
            version=(d.get("version") or "").strip(),
            revision=(d.get("revision") or "").strip(),
            source=(d.get("source") or default_source),  # type: ignore[arg-type]
            product_id=(d.get("product_id") or "").strip(),
        )

    def as_dict(self) -> KeyDict:
        return {
            "company": self.company,
            "product": self.product,
            "version": self.version,
            "revision": self.revision,
            "source": self.source,
            "product_id": self.product_id,
        }


@dataclass
class BatchExportOptions:
    output_dir: Path
    formats: Set[str] = field(default_factory=lambda: {"pdf"})
    include_msds: bool = True
    include_tds: bool = False
    include_ghs: bool = False
    ghs_template_id: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    delivery_mode: DeliveryMode = "files"
    include_manifest: bool = True
    flat_mode: bool = True


@dataclass
class ProductExportItem:
    product: str
    version: str
    revision: str
    company: str = ""
    product_id: str = ""
    ghs_source: str = ""
    files: Dict[str, Path] = field(default_factory=dict)
    skipped: Dict[str, str] = field(default_factory=dict)
    errors: Dict[str, str] = field(default_factory=dict)


@dataclass
class BatchExportResult:
    success: int
    failed: List[Tuple[str, str]]
    items: List[ProductExportItem]
    output_paths: List[Path]


def resolve_msds_record(
    key: ExportRecordKey,
    msds_db: Optional[MSDSDatabase] = None,
) -> Optional[Dict]:
    db = msds_db or MSDSDatabase()
    pid = (key.product_id or "").strip()
    if pid:
        for r in db.rows:
            if (r.get("产品ID") or "").strip() != pid:
                continue
            if key.company and (r.get("公司名称") or "").strip() != key.company:
                continue
            if key.version and (r.get("版本号") or "").strip() != key.version:
                continue
            if key.revision and (r.get("修订日期") or "").strip() != key.revision:
                continue
            return r
        latest = db.get_latest_by_product_id(pid, company=key.company)
        if latest:
            return latest
    for r in db.rows:
        if (
            (r.get("公司名称") or "").strip() == key.company
            and (r.get("产品名称") or "").strip() == key.product
            and (r.get("版本号") or "").strip() == key.version
            and (r.get("修订日期") or "").strip() == key.revision
        ):
            return r
    return None


def resolve_tds_record(
    key: ExportRecordKey,
    tds_db: Optional[TDSDatabase] = None,
) -> Optional[Dict]:
    db = tds_db or TDSDatabase()
    pid = (key.product_id or "").strip()
    if pid:
        for r in db.rows:
            if (r.get("产品ID") or "").strip() != pid:
                continue
            if key.company and (r.get("公司名称") or "").strip() != key.company:
                continue
            if key.version and (r.get("版本号") or "").strip() != key.version:
                continue
            if key.revision and (r.get("修订日期") or "").strip() != key.revision:
                continue
            return r
        latest = db.get_latest_by_product_id(pid, company=key.company)
        if latest:
            return latest
    for r in db.rows:
        if (
            (r.get("公司名称") or "").strip() == key.company
            and (r.get("产品名称") or "").strip() == key.product
            and (r.get("版本号") or "").strip() == key.version
            and (r.get("修订日期") or "").strip() == key.revision
        ):
            return r
    return None


def resolve_tds_for_msds(
    msds_rec: Dict,
    tds_db: Optional[TDSDatabase] = None,
) -> Optional[Dict]:
    """优先按 product_id 匹配 TDS，再精确四元组，最后按产品名模糊匹配。"""
    db = tds_db or TDSDatabase()
    pid = (msds_rec.get("产品ID") or "").strip()
    if not pid:
        try:
            from src.product_linkage import resolve_product_id_for_record
            pid = resolve_product_id_for_record(msds_rec)
        except ImportError:
            pass
    if pid:
        company = (msds_rec.get("公司名称") or "").strip()
        matches = db.get_by_product_id(pid, company=company)
        if matches:
            product = (msds_rec.get("产品名称") or "").strip()
            version = (msds_rec.get("版本号") or "").strip()
            revision = (msds_rec.get("修订日期") or "").strip()
            for r in matches:
                if (
                    (r.get("公司名称") or "").strip() == company
                    and (r.get("产品名称") or "").strip() == product
                    and (r.get("版本号") or "").strip() == version
                    and (r.get("修订日期") or "").strip() == revision
                ):
                    return r
            return matches[0]

    company = (msds_rec.get("公司名称") or "").strip()
    product = (msds_rec.get("产品名称") or "").strip()
    version = (msds_rec.get("版本号") or "").strip()
    revision = (msds_rec.get("修订日期") or "").strip()

    for r in db.rows:
        if (
            (r.get("公司名称") or "").strip() == company
            and (r.get("产品名称") or "").strip() == product
            and (r.get("版本号") or "").strip() == version
            and (r.get("修订日期") or "").strip() == revision
        ):
            return r

    return db.get_latest_by_product_name(product)


def _resolve_ghs_template_id(template_id: Optional[str]) -> str:
    from src.ghs_batch_exporter import resolve_ghs_template_id

    return resolve_ghs_template_id(template_id)


def export_msds_record(rec: Dict, path: Path, fmt: str) -> Path:
    form_data = msds_record_to_form_data(rec)
    logo = (rec.get("logo_path") or "").strip() or None
    path = _unique_path(path)
    if fmt == "pdf":
        from src.msds_export_helper import export_msds_pdf_from_form_data

        ok = export_msds_pdf_from_form_data(form_data, path, logo_path=logo)
    elif fmt == "docx":
        from src.msds_export_helper import resolve_msds_export_template
        from src.word_exporter import export_msds_to_word

        template = resolve_msds_export_template(form_data)
        ok = export_msds_to_word(form_data, path, logo_path=logo, template=template)
    else:
        raise ValueError(f"不支持的格式: {fmt}")
    if not ok:
        raise RuntimeError("MSDS 导出失败")
    return path


def export_tds_record(rec: Dict, path: Path, fmt: str) -> Path:
    form_data = tds_record_to_form_data(rec)
    logo = (rec.get("logo_path") or "").strip() or None
    path = _unique_path(path)
    if fmt == "pdf":
        from src.tds_export_helper import export_tds_pdf_from_form_data

        ok = export_tds_pdf_from_form_data(form_data, path, logo_path=logo)
    elif fmt == "docx":
        from src.tds_export_helper import export_tds_word_from_form_data

        ok = export_tds_word_from_form_data(form_data, path, logo_path=logo)
    else:
        raise ValueError(f"不支持的格式: {fmt}")
    if not ok:
        raise RuntimeError("TDS 导出失败")
    return path


def export_ghs_for_msds(
    rec: Dict,
    path: Path,
    template_id: Optional[str] = None,
    element_visibility: Optional[Dict[str, bool]] = None,
) -> Tuple[Path, str]:
    from src.ghs_batch_exporter import render_ghs_label_pdf_for_msds

    path = _unique_path(path)
    ok, source = render_ghs_label_pdf_for_msds(
        rec,
        path,
        template_id=template_id,
        element_visibility=element_visibility,
    )
    if not ok:
        raise RuntimeError("GHS 标签 PDF 导出失败")
    return path, source


def _msds_output_name(rec: Dict, fmt: str) -> str:
    product = (rec.get("产品名称") or "").strip()
    version = (rec.get("版本号") or "").strip()
    revision = (rec.get("修订日期") or "").strip()
    ext = ".pdf" if fmt == "pdf" else ".docx"
    name, err = get_msds_filename(product, revision, version, ext)
    if err or not name:
        raise ValueError(err or "无法生成 MSDS 文件名")
    return name


def _tds_output_name(rec: Dict, fmt: str) -> str:
    product = (rec.get("产品名称") or "").strip()
    version = (rec.get("版本号") or "").strip()
    revision = (rec.get("修订日期") or "").strip()
    ext = ".pdf" if fmt == "pdf" else ".docx"
    name, err = get_tds_filename(product, version, revision, ext)
    if err or not name:
        raise ValueError(err or "无法生成 TDS 文件名")
    return name


def _validate_export_types(options: BatchExportOptions) -> None:
    if not options.include_msds and not options.include_tds and not options.include_ghs:
        raise ValueError("请至少选择一种交付文件类型（MSDS / TDS / GHS）。")


def _filter_keys(keys: List[ExportRecordKey], options: BatchExportOptions) -> List[ExportRecordKey]:
    out: List[ExportRecordKey] = []
    for k in keys:
        if _date_in_range(k.revision, options.date_from, options.date_to):
            out.append(k)
    return out


def _product_subdir_name(item: ProductExportItem, used: Set[str]) -> str:
    if item.product_id:
        base = f"{item.product_id}_{_sanitize_dirname(item.product)}"
    else:
        base = _sanitize_dirname(item.product) or "未命名"
    candidate = base
    if candidate in used:
        suffix = _sanitize_dirname(f"{item.product}_{item.version}_{item.revision}")
        candidate = suffix or f"{base}_{len(used)+1}"
    n = 2
    while candidate in used:
        candidate = f"{base}_{n}"
        n += 1
    used.add(candidate)
    return candidate


def _export_product_delivery(
    key: ExportRecordKey,
    product_dir: Path,
    options: BatchExportOptions,
    msds_db: MSDSDatabase,
    tds_db: TDSDatabase,
) -> ProductExportItem:
    item = ProductExportItem(
        product=key.product,
        version=key.version,
        revision=key.revision,
        company=key.company,
        product_id=key.product_id,
    )
    product_dir.mkdir(parents=True, exist_ok=True)

    msds_rec: Optional[Dict] = None
    tds_rec: Optional[Dict] = None

    if key.source == "msds":
        msds_rec = resolve_msds_record(key, msds_db)
        if not msds_rec:
            item.errors["record"] = "未找到 MSDS 记录"
            return item
        if not item.product_id:
            item.product_id = (msds_rec.get("产品ID") or "").strip()
    else:
        tds_rec = resolve_tds_record(key, tds_db)
        if not tds_rec:
            item.errors["record"] = "未找到 TDS 记录"
            return item
        if not item.product_id:
            item.product_id = (tds_rec.get("产品ID") or "").strip()

    fmt = "pdf"

    if options.include_msds:
        if key.source != "msds":
            item.skipped["msds"] = "记录来源为 TDS"
        elif msds_rec:
            try:
                out = product_dir / _msds_output_name(msds_rec, fmt)
                item.files["msds"] = export_msds_record(msds_rec, out, fmt)
            except Exception as e:
                item.errors["msds"] = str(e)

    if options.include_tds:
        if key.source == "tds":
            if tds_rec:
                try:
                    out = product_dir / _tds_output_name(tds_rec, fmt)
                    item.files["tds"] = export_tds_record(tds_rec, out, fmt)
                except Exception as e:
                    item.errors["tds"] = str(e)
        elif msds_rec:
            matched = resolve_tds_for_msds(msds_rec, tds_db)
            if not matched:
                item.skipped["tds"] = "未找到匹配 TDS"
            else:
                try:
                    out = product_dir / _tds_output_name(matched, fmt)
                    item.files["tds"] = export_tds_record(matched, out, fmt)
                except Exception as e:
                    item.errors["tds"] = str(e)

    if options.include_ghs:
        if key.source != "msds" or not msds_rec:
            item.skipped["ghs"] = "需要 MSDS 记录"
        else:
            try:
                ghs_name = _make_ghs_filename(
                    msds_rec.get("产品名称") or key.product,
                    msds_rec.get("版本号") or key.version,
                )
                out = product_dir / ghs_name
                ghs_path, ghs_source = export_ghs_for_msds(msds_rec, out, options.ghs_template_id)
                item.files["ghs"] = ghs_path
                item.ghs_source = ghs_source
            except Exception as e:
                item.errors["ghs"] = str(e)

    return item


def _export_flat_record(
    key: ExportRecordKey,
    options: BatchExportOptions,
    msds_db: MSDSDatabase,
    tds_db: TDSDatabase,
) -> ProductExportItem:
    item = ProductExportItem(
        product=key.product,
        version=key.version,
        revision=key.revision,
        company=key.company,
        product_id=key.product_id,
    )
    out_dir = Path(options.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    msds_rec = resolve_msds_record(key, msds_db) if key.source == "msds" else None
    tds_rec = resolve_tds_record(key, tds_db) if key.source == "tds" else None

    if key.source == "msds" and not msds_rec:
        item.errors["record"] = "未找到 MSDS 记录"
        return item
    if key.source == "tds" and not tds_rec:
        item.errors["record"] = "未找到 TDS 记录"
        return item

    for fmt in sorted(options.formats):
        if options.include_msds and key.source == "msds" and msds_rec:
            try:
                out = out_dir / _msds_output_name(msds_rec, fmt)
                item.files[f"msds_{fmt}"] = export_msds_record(msds_rec, out, fmt)
            except Exception as e:
                item.errors[f"msds_{fmt}"] = str(e)

        if options.include_tds:
            target_tds = tds_rec
            if key.source == "msds" and msds_rec:
                target_tds = resolve_tds_for_msds(msds_rec, tds_db)
                if not target_tds:
                    item.skipped["tds"] = "未找到匹配 TDS"
            if target_tds:
                try:
                    out = out_dir / _tds_output_name(target_tds, fmt)
                    item.files[f"tds_{fmt}"] = export_tds_record(target_tds, out, fmt)
                except Exception as e:
                    item.errors[f"tds_{fmt}"] = str(e)

        if options.include_ghs and key.source == "msds" and msds_rec and fmt == "pdf":
            try:
                ghs_name = _make_ghs_filename(
                    msds_rec.get("产品名称") or key.product,
                    msds_rec.get("版本号") or key.version,
                )
                out = out_dir / ghs_name
                ghs_path, ghs_source = export_ghs_for_msds(msds_rec, out, options.ghs_template_id)
                item.files["ghs"] = ghs_path
                item.ghs_source = ghs_source
            except Exception as e:
                item.errors["ghs"] = str(e)

    return item


def run_batch_export(
    keys: List[KeyDict],
    options: BatchExportOptions,
    progress_cb: ProgressCallback = None,
    *,
    default_source: SourceType = "msds",
) -> BatchExportResult:
    """平铺批量导出到 output_dir。"""
    _validate_export_types(options)
    options = BatchExportOptions(
        **{**options.__dict__, "flat_mode": True},
    )
    export_keys = _filter_keys(
        [ExportRecordKey.from_dict(k, default_source) for k in keys],
        options,
    )
    msds_db = MSDSDatabase()
    tds_db = TDSDatabase()
    items: List[ProductExportItem] = []
    failed: List[Tuple[str, str]] = []
    output_paths: List[Path] = []
    success = 0
    total = len(export_keys)

    for i, key in enumerate(export_keys):
        if progress_cb:
            progress_cb(i, total, key.product)
        item = _export_flat_record(key, options, msds_db, tds_db)
        items.append(item)
        if item.errors.get("record"):
            failed.append((key.product, item.errors["record"]))
            continue
        has_output = bool(item.files)
        has_only_skips = bool(item.skipped) and not item.errors
        if has_output or has_only_skips:
            success += 1
            output_paths.extend(item.files.values())
        elif item.errors:
            label = key.product or "?"
            msg = "; ".join(f"{k}:{v}" for k, v in item.errors.items())
            failed.append((label, msg))

    return BatchExportResult(success=success, failed=failed, items=items, output_paths=output_paths)


def run_delivery_package(
    keys: List[KeyDict],
    options: BatchExportOptions,
    progress_cb: ProgressCallback = None,
    *,
    default_source: SourceType = "msds",
) -> BatchExportResult:
    """客户交付包：分产品子目录 + 封面清单 + 可选 ZIP。"""
    _validate_export_types(options)
    options = BatchExportOptions(
        **{**options.__dict__, "flat_mode": False, "formats": {"pdf"}},
    )
    export_keys = _filter_keys(
        [ExportRecordKey.from_dict(k, default_source) for k in keys],
        options,
    )
    root = Path(options.output_dir)
    root.mkdir(parents=True, exist_ok=True)

    msds_db = MSDSDatabase()
    tds_db = TDSDatabase()
    items: List[ProductExportItem] = []
    failed: List[Tuple[str, str]] = []
    output_paths: List[Path] = [root]
    used_dirs: Set[str] = set()
    success = 0
    total = len(export_keys)

    for i, key in enumerate(export_keys):
        if progress_cb:
            progress_cb(i, total, key.product)
        placeholder = ProductExportItem(
            product=key.product,
            version=key.version,
            revision=key.revision,
            company=key.company,
            product_id=key.product_id,
        )
        sub_name = _product_subdir_name(placeholder, used_dirs)
        product_dir = root / sub_name
        item = _export_product_delivery(key, product_dir, options, msds_db, tds_db)
        items.append(item)

        if item.errors.get("record"):
            failed.append((key.product, item.errors["record"]))
            continue
        if item.files or item.skipped:
            success += 1
            output_paths.extend(item.files.values())
        elif item.errors:
            failed.append((key.product, "; ".join(item.errors.values())))

    from src.delivery_package_builder import finalize_delivery_package

    extra = finalize_delivery_package(root, items, options)
    output_paths.extend(extra)

    return BatchExportResult(success=success, failed=failed, items=items, output_paths=output_paths)
