# -*- coding: utf-8 -*-
"""Word COM 转换：将 .doc 转为 .docx（仅 Windows，需 pywin32）。严格 try...finally word.Quit() 以防僵尸进程。"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from typing import Optional

_COM_AVAILABLE = False
try:
    if sys.platform == "win32":
        import win32com.client
        _COM_AVAILABLE = True
except ImportError:
    pass


def convert_doc_to_docx(source_path: Path) -> Optional[Path]:
    """
    使用 Microsoft Word COM 将 .doc 转为 .docx。
    仅 Windows 且 pywin32 可用时生效。

    :param source_path: 源 .doc 文件路径
    :return: 临时 .docx 路径；失败或不可用时返回 None。调用方负责解析后删除该文件。
    """
    if not _COM_AVAILABLE or sys.platform != "win32":
        return None

    source_path = Path(source_path).resolve()
    if not source_path.exists() or source_path.suffix.lower() != ".doc":
        return None

    fd, temp_docx = tempfile.mkstemp(suffix=".docx")
    import os
    try:
        os.close(fd)
    except Exception:
        pass

    word = None
    doc = None
    try:
        word = win32com.client.Dispatch("Word.Application")
        word.Visible = False
        doc = word.Documents.Open(str(source_path), ReadOnly=True)
        # 16 = wdFormatDocumentDefault (.docx)
        doc.SaveAs2(str(temp_docx), FileFormat=16)
        doc.Close(SaveChanges=False)
        return Path(temp_docx)
    except Exception:
        try:
            Path(temp_docx).unlink(missing_ok=True)
        except Exception:
            pass
        return None
    finally:
        if doc is not None:
            try:
                doc.Close(SaveChanges=False)
            except Exception:
                pass
        if word is not None:
            try:
                word.Quit()
            except Exception:
                pass


def is_com_available() -> bool:
    """是否支持 COM 转换（Windows + pywin32）"""
    return _COM_AVAILABLE and sys.platform == "win32"
