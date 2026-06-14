# -*- coding: utf-8 -*-
"""
PDF解析结果编辑器
提供可编辑的解析结果数据结构，支持字段编辑、验证、置信度与编辑历史。
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional, Set, Tuple

ApplyState = Literal["pending", "accepted", "rejected", "skipped_low"]


@dataclass
class EditableField:
    """可编辑字段"""
    name: str
    value: Any
    original_value: Any
    section_num: int
    is_modified: bool = False
    confidence: float = 1.0
    raw_text: str = ""
    confidence_tier: str = "medium"
    confidence_reasons: List[str] = field(default_factory=list)
    apply_state: ApplyState = "pending"
    matched_keyword: str = ""


@dataclass
class EditableSection:
    """可编辑章节"""
    section_num: int
    title: str
    fields: Dict[str, EditableField] = field(default_factory=dict)
    raw_content: str = ""
    is_complete: bool = True


@dataclass
class EditableParseResult:
    """可编辑的解析结果"""
    sections: Dict[int, EditableSection] = field(default_factory=dict)
    product_name: Optional[str] = None
    cas_numbers: List[str] = field(default_factory=list)
    ingredients: List[Dict[str, Any]] = field(default_factory=list)
    raw_text: str = ""
    page_count: int = 0
    source_file: str = ""
    supplier_name: str = ""
    parse_meta: Dict[str, Any] = field(default_factory=dict)

    _edit_history: List[Dict[str, Any]] = field(default_factory=list)
    _history_index: int = -1
    _max_history_size: int = 50

    def add_field(
        self,
        section_num: int,
        field_name: str,
        value: Any,
        confidence: float = 1.0,
        raw_text: str = "",
        *,
        confidence_tier: str = "medium",
        confidence_reasons: Optional[List[str]] = None,
        matched_keyword: str = "",
    ) -> EditableField:
        if section_num not in self.sections:
            from .pdf_import_constants import get_section_name
            self.sections[section_num] = EditableSection(
                section_num=section_num,
                title=get_section_name(section_num),
            )

        section = self.sections[section_num]
        field_obj = EditableField(
            name=field_name,
            value=value,
            original_value=value,
            section_num=section_num,
            confidence=confidence,
            raw_text=raw_text,
            confidence_tier=confidence_tier,
            confidence_reasons=list(confidence_reasons or []),
            matched_keyword=matched_keyword,
        )
        section.fields[field_name] = field_obj
        return field_obj

    def edit_field(
        self,
        section_num: int,
        field_name: str,
        new_value: Any,
        validate: bool = True,
    ) -> Tuple[bool, Optional[str]]:
        if section_num not in self.sections:
            return False, f"章节 {section_num} 不存在"

        section = self.sections[section_num]
        if field_name not in section.fields:
            return False, f"字段 {field_name} 不存在"

        field_obj = section.fields[field_name]
        if validate:
            is_valid, error_msg = self._validate_field_value(field_name, new_value)
            if not is_valid:
                return False, error_msg

        self._save_edit_history({
            "action": "edit_field",
            "section_num": section_num,
            "field_name": field_name,
            "old_value": field_obj.value,
            "new_value": new_value,
        })

        field_obj.value = new_value
        field_obj.is_modified = new_value != field_obj.original_value
        if field_obj.is_modified:
            field_obj.apply_state = "accepted"
        return True, None

    def delete_field(self, section_num: int, field_name: str) -> bool:
        if section_num not in self.sections:
            return False
        section = self.sections[section_num]
        if field_name not in section.fields:
            return False
        field_obj = section.fields[field_name]
        self._save_edit_history({
            "action": "delete_field",
            "section_num": section_num,
            "field_name": field_name,
            "old_value": field_obj.value,
        })
        del section.fields[field_name]
        return True

    def get_field(self, section_num: int, field_name: str) -> Optional[EditableField]:
        if section_num not in self.sections:
            return None
        return self.sections[section_num].fields.get(field_name)

    def get_all_modified_fields(self) -> List[EditableField]:
        modified = []
        for section in self.sections.values():
            for field_obj in section.fields.values():
                if field_obj.is_modified:
                    modified.append(field_obj)
        return modified

    def get_low_confidence_fields(self, threshold: float = 0.7) -> List[EditableField]:
        low = []
        for section in self.sections.values():
            for field_obj in section.fields.values():
                if field_obj.confidence < threshold:
                    low.append(field_obj)
        return low

    def get_fields_by_tier(self, tier: str) -> List[EditableField]:
        return [
            f
            for s in self.sections.values()
            for f in s.fields.values()
            if f.confidence_tier == tier
        ]

    def mark_applied(self, section_num: int, field_name: str, state: ApplyState = "accepted") -> None:
        fo = self.get_field(section_num, field_name)
        if fo:
            fo.apply_state = state

    def count_by_tier(self) -> Dict[str, int]:
        counts = {"high": 0, "medium": 0, "low": 0}
        for section in self.sections.values():
            for f in section.fields.values():
                tier = f.confidence_tier if f.confidence_tier in counts else "medium"
                counts[tier] += 1
        return counts

    def sections_with_data(self) -> int:
        return sum(1 for s in self.sections.values() if s.fields or s.raw_content.strip())

    def undo(self) -> bool:
        if self._history_index < 0:
            return False
        history_item = self._edit_history[self._history_index]
        self._history_index -= 1
        if history_item["action"] == "edit_field":
            section_num = history_item["section_num"]
            field_name = history_item["field_name"]
            old_value = history_item["old_value"]
            if section_num in self.sections:
                section = self.sections[section_num]
                if field_name in section.fields:
                    field_obj = section.fields[field_name]
                    field_obj.value = old_value
                    field_obj.is_modified = old_value != field_obj.original_value
                    return True
        return False

    def redo(self) -> bool:
        if self._history_index >= len(self._edit_history) - 1:
            return False
        self._history_index += 1
        history_item = self._edit_history[self._history_index]
        if history_item["action"] == "edit_field":
            return self.edit_field(
                history_item["section_num"],
                history_item["field_name"],
                history_item["new_value"],
                validate=False,
            )[0]
        return False

    def _save_edit_history(self, history_item: Dict[str, Any]) -> None:
        if self._history_index < len(self._edit_history) - 1:
            self._edit_history = self._edit_history[: self._history_index + 1]
        self._edit_history.append(history_item)
        self._history_index = len(self._edit_history) - 1
        if len(self._edit_history) > self._max_history_size:
            self._edit_history = self._edit_history[-self._max_history_size :]
            self._history_index = len(self._edit_history) - 1

    def _validate_field_value(self, field_name: str, value: Any) -> Tuple[bool, Optional[str]]:
        if "CAS" in field_name or "cas" in field_name.lower():
            if isinstance(value, str):
                import re
                if value.strip() and not re.match(r"^\d{2,7}-\d{2}-\d$", value.strip()):
                    return False, "无效的CAS号格式"
        return True, None

    def to_form_data(
        self,
        *,
        tier_filter: Optional[Set[str]] = None,
        apply_states: Optional[Set[str]] = None,
        include_all_if_no_filter: bool = True,
    ) -> Dict[str, Any]:
        """导出为 apply_form_data_to_sections 格式。"""
        out: Dict[str, Any] = {}
        has_filter = tier_filter is not None or apply_states is not None
        for section in self.sections.values():
            for field_obj in section.fields.values():
                if has_filter:
                    if tier_filter and field_obj.confidence_tier not in tier_filter:
                        continue
                    if apply_states and field_obj.apply_state not in apply_states:
                        continue
                elif not include_all_if_no_filter:
                    continue
                if field_obj.value is not None and str(field_obj.value).strip():
                    out[field_obj.name] = field_obj.value
        if self.ingredients:
            out["__ingredients__"] = deepcopy(self.ingredients)
        return out

    def to_preview_dict(self, tier_filter: Optional[Set[str]] = None) -> Dict[str, Any]:
        form_data = {
            k: v
            for k, v in self.to_form_data(tier_filter=tier_filter).items()
            if not (isinstance(k, str) and k.startswith("__"))
        }
        sections_text: Dict[int, str] = {}
        sections_raw: Dict[int, str] = {}
        field_sources: Dict[int, Dict[str, str]] = {}
        for sec_num, section in self.sections.items():
            if section.raw_content:
                sections_raw[sec_num] = section.raw_content
            parts = []
            src_map: Dict[str, str] = {}
            for fname, fobj in section.fields.items():
                if tier_filter and fobj.confidence_tier not in tier_filter:
                    continue
                if fobj.value is not None and str(fobj.value).strip():
                    parts.append(f"{fname}: {fobj.value}")
                if fobj.raw_text:
                    src_map[fname] = fobj.raw_text
            if parts:
                sections_text[sec_num] = "\n".join(parts)
            if src_map:
                field_sources[sec_num] = src_map
        return {
            "success": bool(form_data or self.ingredients),
            "message": "校对结果",
            "form_data": form_data,
            "raw_text": self.raw_text,
            "meta": {
                "sections": sections_text,
                "sections_raw": sections_raw,
                "ingredients": deepcopy(self.ingredients),
                "oel_rows": [],
                "field_sources": field_sources,
            },
        }

    def collect_corrections(self) -> List[Dict[str, Any]]:
        out = []
        for section in self.sections.values():
            for f in section.fields.values():
                if f.is_modified or str(f.value) != str(f.original_value):
                    out.append({
                        "section": section.section_num,
                        "field": f.name,
                        "original": f.original_value,
                        "final": f.value,
                        "source_text": f.raw_text,
                    })
        return out

    def to_dict(self) -> Dict[str, Any]:
        result: Dict[str, Any] = {
            "sections": {},
            "product_name": self.product_name,
            "cas_numbers": self.cas_numbers,
            "ingredients": self.ingredients,
            "raw_text": self.raw_text,
            "page_count": self.page_count,
            "source_file": self.source_file,
            "supplier_name": self.supplier_name,
            "parse_meta": self.parse_meta,
        }
        for section_num, section in self.sections.items():
            result["sections"][section_num] = {
                "title": section.title,
                "raw_content": section.raw_content,
                "is_complete": section.is_complete,
                "fields": {
                    name: {
                        "value": f.value,
                        "original_value": f.original_value,
                        "is_modified": f.is_modified,
                        "confidence": f.confidence,
                        "confidence_tier": f.confidence_tier,
                        "confidence_reasons": f.confidence_reasons,
                        "apply_state": f.apply_state,
                        "raw_text": f.raw_text,
                        "matched_keyword": f.matched_keyword,
                    }
                    for name, f in section.fields.items()
                },
            }
        return result

    @classmethod
    def from_preview_dict(cls, preview_dict: Dict[str, Any]) -> "EditableParseResult":
        """从 preview_dict 构建 EditableParseResult。"""
        from .pdf_import_constants import SECTION_FIELDS, get_section_name
        from .vendor_import_profile import detect_supplier_from_form_data

        editable = cls()
        form_data = preview_dict.get("form_data") or {}
        meta = preview_dict.get("meta") or {}
        editable.raw_text = preview_dict.get("raw_text") or ""
        editable.ingredients = list(meta.get("ingredients") or [])
        editable.parse_meta = dict(meta.get("parse_meta") or {})
        editable.source_file = str(meta.get("source_file") or "")
        editable.supplier_name = detect_supplier_from_form_data(form_data)

        sections_raw = meta.get("sections_raw") or {}
        sections_summary = meta.get("sections") or {}
        field_sources = meta.get("field_sources") or {}

        field_to_section: Dict[str, int] = {}
        for sec_num, names in SECTION_FIELDS.items():
            for n in names:
                field_to_section[n] = sec_num

        def _assign_section(key: str) -> int:
            if key in field_to_section:
                return field_to_section[key]
            kl = key.lower()
            for fn, sn in field_to_section.items():
                if kl in fn.lower() or fn.lower() in kl:
                    return sn
            return 16

        for sec_num in range(1, 17):
            raw = sections_raw.get(sec_num) or sections_raw.get(str(sec_num)) or ""
            if not raw and sec_num in sections_summary:
                raw = str(sections_summary[sec_num])
            editable.sections[sec_num] = EditableSection(
                section_num=sec_num,
                title=get_section_name(sec_num),
                raw_content=str(raw),
            )

        for key, value in form_data.items():
            if value is None or not str(value).strip():
                continue
            sec = _assign_section(key)
            src_map = field_sources.get(sec) or field_sources.get(str(sec)) or {}
            raw_snip = src_map.get(key, "")
            editable.add_field(sec, key, value, raw_text=raw_snip)

        if editable.ingredients and 3 in editable.sections:
            editable.sections[3].fields["__ingredients__"] = EditableField(
                name="__ingredients__",
                value=editable.ingredients,
                original_value=deepcopy(editable.ingredients),
                section_num=3,
                confidence=0.7,
                confidence_tier="medium",
            )

        oel_rows = meta.get("oel_rows") or []
        if oel_rows and 8 in editable.sections:
            editable.sections[8].fields["__oel_rows__"] = EditableField(
                name="__oel_rows__",
                value=oel_rows,
                original_value=deepcopy(oel_rows),
                section_num=8,
                confidence=0.7,
                confidence_tier="medium",
            )

        product = form_data.get("产品名称") or form_data.get("Product Name")
        if product:
            editable.product_name = str(product)
        return editable

    @classmethod
    def from_enhanced_pdf_result(
        cls,
        pdf_result: Any,
        field_sources: Optional[Dict[int, Dict[str, str]]] = None,
    ) -> "EditableParseResult":
        editable = cls()
        editable.product_name = getattr(pdf_result, "product_name", None)
        editable.cas_numbers = list(getattr(pdf_result, "cas_numbers", []) or [])
        editable.ingredients = deepcopy(getattr(pdf_result, "ingredients", []) or [])
        editable.raw_text = getattr(pdf_result, "raw_text", "") or ""
        editable.page_count = int(getattr(pdf_result, "page_count", 0) or 0)
        editable.parse_meta = {
            "engine_used": getattr(pdf_result, "engine_used", "") or "",
            "used_ocr": bool(getattr(pdf_result, "used_ocr", False)),
        }
        field_sources = field_sources or {}

        for section_num, section_data in (getattr(pdf_result, "sections", {}) or {}).items():
            from .pdf_import_constants import get_section_name
            sec_num = int(section_num)
            section = EditableSection(
                section_num=sec_num,
                title=get_section_name(sec_num),
                raw_content=(getattr(pdf_result, "raw_sections", {}) or {}).get(sec_num, ""),
            )
            fields = section_data.get("fields", {}) if isinstance(section_data, dict) else {}
            src_map = field_sources.get(sec_num) or field_sources.get(str(sec_num)) or {}
            for field_name, field_value in fields.items():
                if field_name == "ingredients":
                    continue
                section.fields[field_name] = EditableField(
                    name=field_name,
                    value=field_value,
                    original_value=field_value,
                    section_num=sec_num,
                    raw_text=src_map.get(field_name, ""),
                )
            editable.sections[sec_num] = section

        preview_stub = editable.to_preview_dict()
        from .vendor_import_profile import detect_supplier_from_form_data
        editable.supplier_name = detect_supplier_from_form_data(preview_stub.get("form_data") or {})
        return editable

    def to_enhanced_pdf_result_format(self) -> Dict[str, Any]:
        result: Dict[str, Any] = {
            "sections": {},
            "product_name": self.product_name,
            "cas_numbers": self.cas_numbers,
            "ingredients": self.ingredients,
            "raw_text": self.raw_text,
            "page_count": self.page_count,
        }
        for section_num, section in self.sections.items():
            fields = {name: f.value for name, f in section.fields.items() if not name.startswith("__")}
            result["sections"][section_num] = {
                "fields": fields,
                "raw_content": section.raw_content,
            }
        return result


def build_editable_from_preview_dict(
    preview_dict: Dict[str, Any],
    *,
    score: bool = True,
    validation: Any = None,
    confidence_boosts: Optional[Dict[str, float]] = None,
) -> EditableParseResult:
    """构建 EditableParseResult 并可选评分。"""
    editable = EditableParseResult.from_preview_dict(preview_dict)
    if score:
        from .import_confidence_scorer import score_parse_result
        score_parse_result(
            editable,
            validation,
            parse_meta=editable.parse_meta,
            confidence_boosts=confidence_boosts,
        )
    return editable
