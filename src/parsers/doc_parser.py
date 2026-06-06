# -*- coding: utf-8 -*-
"""Word 解析：多引擎提取 + 可选工具，.docx / .doc 提取文本并智能识别关键词填入对应字段"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from .base import BaseParser, ParseResult

try:
    from docx import Document
except ImportError:
    Document = None


class DocParser(BaseParser):
    supported_extensions = [".doc", ".docx"]

    def parse(self, path: str | Path) -> ParseResult:
        path = Path(path)
        if not path.exists():
            return ParseResult(success=False, message=f"文件不存在: {path}")

        suffix = path.suffix.lower()
        raw_text, table_count, engine, meta = self._extract_text(path)
        
        if not raw_text or not raw_text.strip():
            msg = "Word 文档未能提取到有效文本"
            if suffix == ".doc":
                msg += "。.doc 格式需安装 LibreOffice、antiword 或 pypandoc 后方可解析"
            elif suffix == ".docx":
                msg += "。可安装 python-docx、docx2txt、mammoth 或 pypandoc 以增强解析"
            return ParseResult(raw_text=raw_text or "", success=False, message=msg)

        from ..keyword_extractor import extract_fields_from_text

        form_data = extract_fields_from_text(raw_text)
        return ParseResult(
            raw_text=raw_text,
            form_data=form_data,
            success=True,
            message=f"Word 解析成功（{engine}" + (f"，{table_count} 个表格" if table_count > 0 else "") + "）",
            meta={"format": suffix, "engine": engine, "tables": table_count, **meta},
        )

    def _extract_text(self, path: Path) -> tuple[str, int, str, dict]:
        """
        多引擎提取：优先 Word MSDS 适配器，否则仅 python-docx / LibreOffice。
        :return: (raw_text, table_count, engine_used, metadata)
        """
        try:
            from ..word_msds_adapter import extract_word_text
            text, table_count, engine, meta = extract_word_text(path)
            if text and text.strip():
                return text, table_count, engine, meta
        except ImportError:
            pass
        
        # 回退到基础提取
        suffix = path.suffix.lower()
        if suffix == ".docx":
            return self._extract_docx_basic(path)
        else:
            return self._extract_doc_basic(path)

    def _extract_docx_basic(self, path: Path) -> tuple[str, int, str, dict]:
        """基础 .docx 提取（仅 python-docx）"""
        if not Document:
            return "", 0, "", {}
        parts: list[str] = []
        table_count = 0
        try:
            doc = Document(path)
            for p in doc.paragraphs:
                t = p.text.strip()
                if t:
                    parts.append(t)
            table_count = len(doc.tables)
            for table in doc.tables:
                for row in table.rows:
                    cells = [c.text.strip() for c in row.cells if c.text.strip()]
                    if cells:
                        parts.append("\t".join(cells))
            return "\n".join(parts), table_count, "python-docx", {"paragraphs": len(doc.paragraphs)}
        except Exception:
            return "", 0, "", {}

    def _extract_doc_basic(self, path: Path) -> tuple[str, int, str, dict]:
        """基础 .doc 提取（仅 LibreOffice）"""
        text = self._extract_doc_via_libreoffice(path)
        if text:
            return text, 0, "LibreOffice", {}
        return "", 0, "", {}

    def _extract_doc_via_libreoffice(self, path: Path) -> str:
        """使用 LibreOffice 将 .doc 转为 .txt 后读取"""
        soffice = _find_libreoffice()
        if not soffice:
            return ""

        path = path.resolve()
        tmpdir = tempfile.mkdtemp()
        out_dir = Path(tmpdir)
        try:
            kw: dict = {"capture_output": True, "timeout": 60}
            if _is_windows():
                kw["creationflags"] = subprocess.CREATE_NO_WINDOW
            subprocess.run(
                [
                    soffice,
                    "--headless",
                    "--convert-to",
                    "txt",
                    "--outdir",
                    str(out_dir),
                    str(path),
                ],
                **kw,
            )
            txt_name = path.stem + ".txt"
            txt_path = out_dir / txt_name
            if txt_path.exists():
                return txt_path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            pass
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
        return ""


def _find_libreoffice() -> str | None:
    """查找 LibreOffice 可执行路径"""
    if _is_windows():
        for base in [
            Path.home() / "AppData" / "Programs" / "LibreOffice" / "program",
            Path("C:/Program Files/LibreOffice/program"),
            Path("C:/Program Files (x86)/LibreOffice/program"),
        ]:
            exe = base / "soffice.exe"
            if exe.exists():
                return str(exe)
    cmd = shutil.which("soffice") or shutil.which("libreoffice")
    return cmd


def _is_windows() -> bool:
    import sys
    return sys.platform == "win32"
