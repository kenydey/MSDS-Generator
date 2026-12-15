# -*- coding: utf-8 -*-
"""GHS 文本渲染引擎：优先使用本地 GB H/P 中文文本，英文回退 hpstatements。

本模块负责：
- 从本地 hazard_statements/precaution_statements 加载 GB 30000/GB 15258 中文 H/P；
- 从 hpstatements-en/zh.json 加载英文/补充文本；
- 提供按代码列表渲染为中文或英文标准文本的接口；
- 作为全局单例供自动检索/自动填写和导出模块调用。
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Tuple


# 计算项目根目录（src 上一级）
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_BASE_DIR = os.path.dirname(_THIS_DIR)
HPSTATEMENTS_DIR = os.path.join(_BASE_DIR, "hpstatements")
HP_EN_PATH = os.path.join(HPSTATEMENTS_DIR, "hpstatements-en.json")
HP_ZH_PATH = os.path.join(HPSTATEMENTS_DIR, "hpstatements-zh.json")
# 中国 GB 30000/GB 15258 中文文本（本地数据库）优先于 EU CLP 中文文本。
GB_H_PATH = os.path.join(_BASE_DIR, "chemical_database", "hazard_statements.json")
GB_P_PATH = os.path.join(_BASE_DIR, "chemical_database", "precaution_statements.json")


@dataclass(frozen=True)
class Language:
    """渲染语言枚举"""

    ZH: str = "ZH"
    EN: str = "EN"

    @classmethod
    def normalize(cls, lang: str) -> str:
        """将多种写法统一映射为内部使用的 'ZH' 或 'EN'。"""
        if not lang:
            return cls.ZH
        s = str(lang).strip().upper()
        if s in ("ZH", "ZH-CN", "CN", "CHS", "ZH_CN"):
            return cls.ZH
        if s in ("EN", "EN-US", "EN-GB", "EN_US", "EN_GB"):
            return cls.EN
        # 默认中文，方便国内用户
        return cls.ZH


class GHSTextRenderer:
    """使用 mhchem/hpstatements JSON 数据将 GHS H/P 代码渲染为标准文本。"""

    def __init__(
        self,
        en_json_path: Optional[str] = None,
        zh_json_path: Optional[str] = None,
    ) -> None:
        self.en_json_path = en_json_path or HP_EN_PATH
        self.zh_json_path = zh_json_path or HP_ZH_PATH
        # 内部索引：{ "H225": {"EN": "...", "ZH": "..."}, ... }
        self._db: Dict[str, Dict[str, str]] = {}
        # 扁平表 latest/zh/H302 → 文本（与 hp_text_resolver 一致）
        self._flat_zh: Dict[str, str] = {}
        self._gb_zh: Dict[str, str] = {}
        self.zh_source = "mhchem/hpstatements (EU CLP 中文)"
        self.load_database()

    # =============================
    # 1. 数据加载
    # =============================

    def load_database(self) -> None:
        """从本地 JSON 文件加载 hpstatements 数据到内存中。"""
        if not os.path.exists(self.en_json_path):
            raise FileNotFoundError(f"英文 hpstatements JSON 文件不存在: {self.en_json_path}")
        if not os.path.exists(self.zh_json_path):
            raise FileNotFoundError(f"中文 hpstatements JSON 文件不存在: {self.zh_json_path}")

        with open(self.en_json_path, "r", encoding="utf-8") as f_en:
            en_data = json.load(f_en)
        with open(self.zh_json_path, "r", encoding="utf-8") as f_zh:
            zh_data = json.load(f_zh)

        self._db.clear()
        self._flat_zh.clear()
        self._ingest_language_tree(en_data, Language.EN)
        self._ingest_language_tree(zh_data, Language.ZH)
        # 最后用本地 GB H/P 中文文本覆盖 zh；若 GB 数据缺失仍保留 CLP 文本。
        self._load_gb_chinese()
        for code, text in self._gb_zh.items():
            self._db.setdefault(code, {})[Language.ZH] = text
            self._flat_zh[code] = text
        if self._gb_zh:
            self.zh_source = "GB 30000/GB 15258 中文文本（本地 hazard_statements/precaution_statements）"

    def _load_gb_chinese(self) -> None:
        """加载本地 GB H/P 中文文本；覆盖 EU CLP 的 zh 文本。"""
        self._gb_zh.clear()
        pairs = [(GB_H_PATH, "code", "statement"), (GB_P_PATH, "code", "statement")]
        for path, code_key, text_key in pairs:
            if not os.path.exists(path):
                continue
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception:
                continue
            rows = data.get("statements") if isinstance(data, dict) else data
            if not isinstance(rows, list):
                continue
            for row in rows:
                if not isinstance(row, dict):
                    continue
                code = self._normalize_code(str(row.get(code_key) or ""))
                text = self._normalize_statement_text(row.get(text_key))
                if not code:
                    continue
                if text:
                    text = re.sub(r"\s*\n\s*", "", text)
                    # 本地库来自既有中文录入，修正明显的录入错字；不改变化学/法规含义。
                    text = text.replace("啧雾", "喷雾").replace("…….", "……").replace("…… 。", "……")
                    # 本地数据库中同一 P 代码会按危险种类重复出现；文本通常
                    # 相同，取第一条完整文本即可。
                    self._gb_zh.setdefault(code, text)
        # 少数 H 代码（H350i/H360Fd/H361fd 等）本地库没有，用 GB/GHS
        # 常用中文表述补齐，避免导出“未收录”。
        try:
            from src.classification.rules import H_FALLBACK_ZH
            for code, text in H_FALLBACK_ZH.items():
                self._gb_zh.setdefault(self._normalize_code(code), text)
        except Exception:
            pass

    def _ingest_language_tree(self, tree: Any, lang: str) -> None:
        """遍历 JSON 树，收集所有 statements 条目写入内部索引。"""
        lang_norm = Language.normalize(lang)
        for code, text in self._extract_statements_from_tree(tree):
            code = (code or "").strip()
            if not code:
                continue
            text_str = self._normalize_statement_text(text)
            if not text_str:
                continue
            if code not in self._db:
                self._db[code] = {}
            # 同一代码多次出现时，以最后一次为准（通常是 latest）
            self._db[code][lang_norm] = text_str

    def _extract_statements_from_tree(self, node: Any) -> Iterable[Tuple[str, Any]]:
        """深度优先遍历 JSON，查找所有 'statements' 字段并返回 (code, text)。"""
        if isinstance(node, dict):
            if "statements" in node and isinstance(node["statements"], dict):
                for full_key, value in node["statements"].items():
                    # mhchem 形式为 'latest/en/H225'，取最后一段作为代码
                    if isinstance(full_key, str) and "/" in full_key:
                        code = full_key.split("/")[-1]
                    else:
                        code = full_key
                    yield code, value

            for v in node.values():
                # 继续向下递归
                for item in self._extract_statements_from_tree(v):
                    yield item

        elif isinstance(node, list):
            for item in node:
                for sub in self._extract_statements_from_tree(item):
                    yield sub

    @staticmethod
    def _normalize_statement_text(raw: Any) -> str:
        """将 mhchem 的 value 统一转成纯文本。"""
        if isinstance(raw, str):
            return raw.strip()
        if isinstance(raw, dict):
            for key in ("text", "sentence", "value"):
                v = raw.get(key)
                if isinstance(v, str):
                    return v.strip()
        return ""

    # =============================
    # 2. 文本渲染
    # =============================

    def _lookup_code(self, code: str, lang: str) -> Optional[str]:
        lang_norm = Language.normalize(lang)
        entry = self._db.get(code)
        if entry and lang_norm in entry:
            return entry[lang_norm]
        if lang_norm == Language.ZH:
            flat = self._flat_zh.get(code)
            if flat:
                return flat
            return None
        if entry:
            return entry.get(lang_norm) or entry.get(Language.EN)
        return None

    def _not_found_message(self, code: str, lang: str) -> str:
        if Language.normalize(lang) == Language.ZH:
            return "（本地名录未收录该代码）"
        return f"[Code Not Found: {code}]"

    def _apply_template_defaults(self, code: str, text: str, lang: str) -> str:
        """根据常见规则对占位符做温和的默认填充。

        设计原则：
        - 只在模板非常明确、不会改变法规含义时填充；
        - 其它复杂情况仍然保留 [...]，交由用户在 UI 中人工完善。
        """
        lang_norm = Language.normalize(lang)
        txt = text

        # 示例：P370+P380+P375[+P378] 中的可选 P378，默认启用
        if code == "P370+P380+P375[+P378]":
            if lang_norm == Language.ZH:
                # 中文版本通常已经是完整句子，这里仅移除方括号表达的“可选”
                txt = txt.replace("[+P378]", "P378")
            else:
                txt = txt.replace("[+P378]", "P378")

        # 其它代码暂不做任何自动修改
        return txt

    def _post_process_text(self, code: str, text: str, lang: str, add_suffix: bool = True) -> str:
        """占位符检测、默认参数填充、句号补全、备注追加。"""
        lang_norm = Language.normalize(lang)
        txt = (text or "").strip()

        # 先应用（未来可配置的）默认模板
        txt = self._apply_template_defaults(code, txt, lang_norm)

        # 占位符检测
        has_placeholder = ("..." in txt) or ("[" in txt and "]" in txt)

        # 句号补全
        if add_suffix:
            if lang_norm == Language.ZH:
                if not txt.endswith(("。", "！", "？")):
                    txt = txt + "。"
            else:
                if not txt.endswith((".", "!", "?")):
                    txt = txt + "."

        # 备注“需人工完善”
        if has_placeholder:
            if lang_norm == Language.ZH:
                txt = f"{txt}（需人工完善）"
            else:
                txt = f"{txt} (needs manual completion)"

        return txt

    @staticmethod
    def _normalize_code(raw: str) -> str:
        """归一化 H/P 代码：统一大写、去除多余空格、P301 + P310 → P301+P310。
        
        注意：某些代码（如 H360Fd, H361f）需要保留大小写混合，因为小写字母有特定含义。
        """
        s = (raw or "").strip()
        if not s:
            return ""
        
        # 去除代码中的空白（包括本地库中“P403+P23 3”这类录入空格）。
        parts = [re.sub(r"\s+", "", p) for p in s.split("+") if p.strip()]
        
        # 检查是否为需要保留大小写的特殊代码（包含小写字母的 H360/H361 变体）
        normalized_parts = []
        for part in parts:
            # 如果代码包含小写字母（如 H360Fd, H361f），保留原始大小写
            if any(c.islower() for c in part):
                normalized_parts.append(part)
            else:
                # 否则转换为大写
                normalized_parts.append(part.upper())
        
        return "+".join(normalized_parts)

    def render_statement(self, codes: Iterable[str], lang: str) -> List[str]:
        """按代码列表渲染为语句列表。"""
        lang_norm = Language.normalize(lang)
        results: List[str] = []

        for raw in codes:
            code = self._normalize_code(raw)
            if not code:
                continue

            # 尝试完整组合键（如 P301+P310）
            base_text = self._lookup_code(code, lang_norm)
            if base_text is not None:
                results.append(self._post_process_text(code, base_text, lang_norm))
                continue

            # 组合键不存在时，拆分子代码
            parts = [p.strip() for p in code.split("+") if p.strip()]
            if len(parts) <= 1:
                results.append(self._not_found_message(code, lang_norm))
                continue

            sub_texts: List[str] = []
            for part in parts:
                txt = self._lookup_code(part, lang_norm)
                if txt is None:
                    sub_texts.append(self._not_found_message(part, lang_norm))
                else:
                    # 子句内部不强制再补句号，由外层统一处理
                    sub_texts.append(self._post_process_text(part, txt, lang_norm, add_suffix=False))

            if lang_norm == Language.ZH:
                joined = "。".join(sub_texts)
                if not joined.endswith("。"):
                    joined += "。"
            else:
                joined = ". ".join(s.rstrip(". ") for s in sub_texts)
                if not joined.endswith("."):
                    joined += "."

            results.append(joined)

        return results

    # =============================
    # 3. UI 集成接口
    # =============================

    def get_formatted_block(self, codes: Iterable[str], lang: str) -> str:
        """将 H 或 P 代码列表渲染为多行文本块。"""
        sentences = self.render_statement(codes, lang)
        sentences = [s for s in sentences if s.strip()]
        return "\n".join(sentences)


# =============================
# 4. 模块级单例（懒加载）
# =============================

_default_renderer: Optional[GHSTextRenderer] = None


def get_default_renderer() -> GHSTextRenderer:
    """获取全局 GHSTextRenderer 单例，避免重复 IO。"""
    global _default_renderer
    if _default_renderer is None:
        _default_renderer = GHSTextRenderer()
    return _default_renderer

