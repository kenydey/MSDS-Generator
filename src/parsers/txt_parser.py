# -*- coding: utf-8 -*-
"""纯文本解析：读取 TXT 并进行关键词识别"""

from __future__ import annotations

from pathlib import Path

from .base import BaseParser, ParseResult


class TXTParser(BaseParser):
    supported_extensions = [".txt"]

    def parse(self, path: str | Path) -> ParseResult:
        path = Path(path)
        if not path.exists():
            return ParseResult(success=False, message=f"文件不存在: {path}")

        raw_text = self._read_text(path)
        if not raw_text.strip():
            return ParseResult(
                raw_text=raw_text,
                success=True,
                form_data={},
                message="文件为空，未解析出字段",
            )

        from ..keyword_extractor import extract_fields_from_text

        form_data = extract_fields_from_text(raw_text)
        return ParseResult(
            raw_text=raw_text,
            form_data=form_data,
            success=True,
            message="TXT 解析成功",
        )

    def _read_text(self, path: Path) -> str:
        """尝试 UTF-8，失败时用 chardet 检测编码"""
        try:
            with open(path, "r", encoding="utf-8") as f:
                return f.read()
        except UnicodeDecodeError:
            pass
        try:
            import chardet
            with open(path, "rb") as f:
                raw = f.read()
            enc = chardet.detect(raw)
            c = enc.get("encoding") or "utf-8"
            return raw.decode(c, errors="replace")
        except Exception:
            return ""
