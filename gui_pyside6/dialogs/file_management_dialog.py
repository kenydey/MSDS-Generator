# -*- coding: utf-8 -*-
"""文件管理 - MSDS 导入弹窗：支持 JSON、Word、PDF 三种文件导入，解析预览并应用到表单"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, TYPE_CHECKING

_log = logging.getLogger(__name__)

from PySide6.QtWidgets import (
    QDialog,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QFileDialog,
    QMessageBox,
    QFrame,
    QGridLayout,
)
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QFont

if TYPE_CHECKING:
    from ..main_window import MSDSMainWindow

# 16 部分标题（与 main_window 一致）
SECTION_NAMES = [
    "第一部分 化学品及企业标识", "第二部分 危险性概述", "第三部分 组成/成分信息",
    "第四部分 急救措施", "第五部分 消防措施", "第六部分 泄漏应急措施",
    "第七部分 操作处置与储存", "第八部分 接触控制和个体防护", "第九部分 理化性质",
    "第十部分 稳定性和反应性", "第十一部分 毒理学信息", "第十二部分 生态学信息",
    "第十三部分 废弃处置", "第十四部分 运输信息", "第十五部分 法规信息",
    "第十六部分 其他信息",
]

# 延迟导入解析模块
MSDS_PARSER_AVAILABLE = False
parse_msds_file = None
MSDSParseResult = None
try:
    from src.msds_parser import parse_msds_file as _parse_msds, MSDSParseResult as _MSDSResult
    parse_msds_file = _parse_msds
    MSDSParseResult = _MSDSResult
    MSDS_PARSER_AVAILABLE = True
except ImportError:
    pass

ENHANCED_PDF_IMPORTER_AVAILABLE = False
import_pdf_enhanced = None
EnhancedPDFParseResult = None
try:
    from src.enhanced_pdf_importer import import_pdf_enhanced as _import_pdf, EnhancedPDFParseResult as _EnhancedResult
    import_pdf_enhanced = _import_pdf
    EnhancedPDFParseResult = _EnhancedResult
    ENHANCED_PDF_IMPORTER_AVAILABLE = True
except ImportError:
    pass

try:
    from src.file_manager import parse_uploaded_file, is_supported, SUPPORTED_EXTENSIONS_READABLE
except ImportError:
    parse_uploaded_file = None
    is_supported = lambda _: False
    SUPPORTED_EXTENSIONS_READABLE = ""


class PDFParseWorker(QThread):
    """后台线程：解析 PDF 文件"""
    finished = Signal(object)  # EnhancedPDFParseResult
    error = Signal(str)
    progress = Signal(str)  # 进度消息，用于主线程更新 UI

    def __init__(self, file_path: str):
        super().__init__()
        self._file_path = file_path

    def run(self):
        try:
            def progress_cb(msg: str):
                self.progress.emit(msg)
            try:
                from src.pdf_import_orchestrator import import_pdf_with_progress
                preview_dict = import_pdf_with_progress(self._file_path, progress_callback=progress_cb)
                if preview_dict.get("success"):
                    self.finished.emit(preview_dict)
                else:
                    self.finished.emit(preview_dict)
            except ImportError:
                if ENHANCED_PDF_IMPORTER_AVAILABLE and import_pdf_enhanced:
                    result = import_pdf_enhanced(
                        self._file_path,
                        progress_callback=progress_cb,
                        use_ocr=True,
                    )
                    if result.success and (result.sections or result.ingredients or result.product_name):
                        try:
                            from src.pdf_parser_with_progress import enhanced_pdf_result_to_preview_format
                            preview_dict = enhanced_pdf_result_to_preview_format(result, progress_callback=progress_cb)
                            self.finished.emit(preview_dict)
                        except Exception:
                            self.finished.emit(result)
                    else:
                        self.finished.emit(result)
                else:
                    self.error.emit("PDF 导入模块不可用，请安装相关依赖。")
        except Exception as e:
            import traceback
            self.error.emit(f"{str(e)}\n{traceback.format_exc()}")


class WordImportWorker(QThread):
    """后台线程：解析 Word 文件（.doc/.docx），支持 COM 转换与进度反馈"""
    finished = Signal(object)  # dict: success, form_data, raw_text, meta
    error = Signal(str)
    progress = Signal(str)

    def __init__(self, file_path: str):
        super().__init__()
        self._file_path = file_path

    def run(self):
        import sys
        if sys.platform == "win32":
            try:
                import pythoncom
                pythoncom.CoInitialize()
            except Exception:
                pass
        try:
            from src.word_parser_with_progress import parse_word_msds_with_progress
            def progress_cb(msg: str):
                self.progress.emit(msg)
            result = parse_word_msds_with_progress(
                Path(self._file_path),
                progress_callback=progress_cb,
            )
            self.finished.emit(result)
        except Exception as e:
            import traceback
            self.error.emit(f"{str(e)}\n{traceback.format_exc()}")


class JSONImportWorker(QThread):
    """后台线程：解析 JSON 文件，支持进度反馈"""
    finished = Signal(object)  # dict: success, form_data, raw_text, meta
    error = Signal(str)
    progress = Signal(str)

    def __init__(self, file_path: str):
        super().__init__()
        self._file_path = file_path

    def run(self):
        try:
            from src.json_parser_with_progress import parse_json_msds_with_progress

            def progress_cb(msg: str):
                self.progress.emit(msg)

            result = parse_json_msds_with_progress(
                Path(self._file_path),
                progress_callback=progress_cb,
            )
            self.finished.emit(result)
        except Exception as e:
            import traceback
            self.error.emit(f"{str(e)}\n{traceback.format_exc()}")


class FileManagementDialog(QDialog):
    """文件管理 - MSDS 导入：四种文件导入、解析预览、应用到表单"""

    def __init__(self, main_window: "MSDSMainWindow", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._main = main_window
        self._parsed_data: Optional[Dict[str, Any]] = None
        self._pdf_worker: Optional[PDFParseWorker] = None
        self._json_worker: Optional[JSONImportWorker] = None
        self._current_pdf_path: Optional[str] = None
        self.setWindowTitle("文件管理 - MSDS导入")
        self.setMinimumSize(800, 600)
        self.resize(850, 650)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        # 标题
        title = QLabel("文件管理 - MSDS导入")
        title.setStyleSheet("font-weight: bold; font-size: 16pt; color: #333;")
        layout.addWidget(title)

        # 说明
        info = QLabel("选择文件格式导入MSDS数据，系统将自动识别16个GHS部分并填充到表单")
        info.setStyleSheet("font-size: 9pt; color: #6b7280;")
        layout.addWidget(info)

        # 三个导入按钮（单行等宽）
        btn_frame = QFrame()
        btn_frame.setStyleSheet("QFrame { background: transparent; }")
        btn_layout = QGridLayout(btn_frame)

        json_btn = QPushButton("从JSON文件导入")
        json_btn.setStyleSheet("background: #10b981; color: white; border: none; padding: 12px 25px; font-size: 10pt;")
        json_btn.setCursor(Qt.PointingHandCursor)
        json_btn.clicked.connect(self._import_from_json)

        word_btn = QPushButton("从Word文件导入")
        word_btn.setStyleSheet("background: #2563eb; color: white; border: none; padding: 12px 25px; font-size: 10pt;")
        word_btn.setCursor(Qt.PointingHandCursor)
        word_btn.clicked.connect(self._import_from_word)

        pdf_btn = QPushButton("从PDF文件导入")
        pdf_btn.setStyleSheet("background: #dc2626; color: white; border: none; padding: 12px 25px; font-size: 10pt;")
        pdf_btn.setCursor(Qt.PointingHandCursor)
        pdf_btn.clicked.connect(self._import_from_pdf)

        btn_layout.addWidget(json_btn, 0, 0)
        btn_layout.addWidget(word_btn, 0, 1)
        btn_layout.addWidget(pdf_btn, 0, 2)
        btn_layout.setColumnStretch(0, 1)
        btn_layout.setColumnStretch(1, 1)
        btn_layout.setColumnStretch(2, 1)
        layout.addWidget(btn_frame)

        # 解析预览区域
        preview_label = QLabel("解析预览：")
        preview_label.setStyleSheet("font-weight: bold; font-size: 9pt;")
        layout.addWidget(preview_label)
        self._preview_text = QTextEdit()
        self._preview_text.setReadOnly(True)
        self._preview_text.setMinimumHeight(200)
        self._preview_text.setStyleSheet("font-family: 'Microsoft YaHei'; font-size: 9pt;")
        layout.addWidget(self._preview_text, 1)

        # 底部按钮
        bottom = QHBoxLayout()
        bottom.addStretch()
        apply_btn = QPushButton("应用到表单")
        apply_btn.setStyleSheet("background: #10b981; color: white; border: none; padding: 8px 20px;")
        apply_btn.setCursor(Qt.PointingHandCursor)
        apply_btn.clicked.connect(self._apply_parsed_data)
        bottom.addWidget(apply_btn)

        close_btn = QPushButton("关闭")
        close_btn.setStyleSheet("background: #6b7280; color: white; border: none; padding: 8px 20px;")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self.accept)
        bottom.addWidget(close_btn)
        layout.addLayout(bottom)

    def _import_from_json(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择JSON文件", "",
            "JSON files (*.json);;All files (*.*)"
        )
        if path:
            self._parse_and_preview_json_enhanced(path)

    def _import_from_word(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择Word文件", "",
            "Word files (*.doc *.docx);;All files (*.*)"
        )
        if path:
            self._parse_and_preview_word_enhanced(path)

    def _import_from_pdf(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "选择PDF文件（可多选）", "",
            "PDF files (*.pdf);;All files (*.*)"
        )
        if not paths:
            return
        if len(paths) == 1:
            self._parse_and_preview_pdf_enhanced(paths[0])
        else:
            self._batch_import_pdfs(paths)

    def _parse_and_preview_word_enhanced(self, file_path: str):
        """Word 导入：后台解析，实时进度，解析完成后弹出 ImportPreviewDialog"""
        path = Path(file_path)
        if not path.exists():
            QMessageBox.critical(self, "错误", f"文件不存在：{path}")
            return

        self._preview_text.clear()
        self._preview_text.append(f"正在解析 Word 文件：{path.name}\n")
        self._preview_text.append("=" * 60)
        self.repaint()

        self._word_worker = WordImportWorker(file_path)
        self._word_worker.finished.connect(self._on_word_finished)
        self._word_worker.error.connect(self._on_word_error)
        self._word_worker.progress.connect(self._on_word_progress)
        self._word_worker.start()

    def _on_word_progress(self, msg: str):
        """Word 解析进度回调"""
        self._preview_text.append(msg)
        self._preview_text.verticalScrollBar().setValue(self._preview_text.verticalScrollBar().maximum())

    def _on_word_finished(self, result: Dict[str, Any]):
        """Word 解析完成，弹出 ImportPreviewDialog"""
        if not result.get("success"):
            self._preview_text.append(f"\n✗ {result.get('message', '解析失败')}")
            return
        form_data = result.get("form_data", {})
        meta = result.get("meta", {})
        sections = meta.get("sections", {})
        ingredients = meta.get("ingredients")
        oel_rows = meta.get("oel_rows")
        raw_text = result.get("raw_text", "")
        self._parsed_data = result
        self._preview_text.append(f"\n✓ {result.get('message', '解析成功')}\n")
        self._preview_text.append(f"识别到 {len(sections)} 个章节，{len(form_data)} 个字段\n")
        try:
            from .import_preview_dialog import ImportPreviewDialog
            if ImportPreviewDialog:
                preview = ImportPreviewDialog(self._main, self)
                preview.set_data(
                    form_data,
                    sections,
                    raw_text=raw_text,
                    ingredients=ingredients,
                    oel_rows=oel_rows,
                    field_sources=meta.get("field_sources"),
                )
                preview.exec()
        except Exception as e:
            _log.warning("ImportPreviewDialog 打开失败: %s", e)
            self._preview_text.append(f"\n预览窗口打开失败：{e}")

    def _on_word_error(self, err_msg: str):
        """Word 解析错误"""
        self._preview_text.append(f"\n✗ 解析失败\n{err_msg}")
        QMessageBox.critical(self, "错误", f"Word 解析失败：{err_msg.split(chr(10))[0]}")

    def _parse_and_preview_json_enhanced(self, file_path: str):
        """JSON 导入：后台解析，实时进度，解析完成后弹出 ImportPreviewDialog"""
        path = Path(file_path)
        if not path.exists():
            QMessageBox.critical(self, "错误", f"文件不存在：{path}")
            return

        self._preview_text.clear()
        self._preview_text.append(f"正在解析 JSON 文件：{path.name}\n")
        self._preview_text.append("=" * 60)
        self.repaint()

        self._json_worker = JSONImportWorker(file_path)
        self._json_worker.finished.connect(self._on_json_finished)
        self._json_worker.error.connect(self._on_json_error)
        self._json_worker.progress.connect(self._on_json_progress)
        self._json_worker.start()

    def _on_json_progress(self, msg: str):
        """JSON 解析进度回调"""
        self._preview_text.append(msg)
        self._preview_text.verticalScrollBar().setValue(self._preview_text.verticalScrollBar().maximum())

    def _on_json_finished(self, result: Dict[str, Any]):
        """JSON 解析完成，弹出 ImportPreviewDialog"""
        if not result.get("success"):
            self._preview_text.append(f"\n✗ {result.get('message', '解析失败')}")
            return
        form_data = result.get("form_data", {})
        meta = result.get("meta", {})
        sections = meta.get("sections", {})
        ingredients = meta.get("ingredients")
        oel_rows = meta.get("oel_rows")
        raw_text = result.get("raw_text", "")
        self._parsed_data = result
        self._preview_text.append(f"\n✓ {result.get('message', '解析成功')}\n")
        self._preview_text.append(f"识别到 {len(sections)} 个章节，{len(form_data)} 个字段\n")
        try:
            from .import_preview_dialog import ImportPreviewDialog
            if ImportPreviewDialog:
                preview = ImportPreviewDialog(self._main, self)
                preview.set_data(
                    form_data,
                    sections,
                    raw_text=raw_text,
                    ingredients=ingredients,
                    oel_rows=oel_rows,
                    field_sources=meta.get("field_sources"),
                )
                preview.exec()
        except Exception as e:
            _log.warning("ImportPreviewDialog 打开失败: %s", e)
            self._preview_text.append(f"\n预览窗口打开失败：{e}")

    def _on_json_error(self, err_msg: str):
        """JSON 解析错误"""
        self._preview_text.append(f"\n✗ 解析失败\n{err_msg}")
        QMessageBox.critical(self, "错误", f"JSON 解析失败：{err_msg.split(chr(10))[0]}")

    def _parse_and_preview_file(self, file_path: str, format_type: str):
        """解析 JSON/Word/PDF 文件并显示预览"""
        path = Path(file_path)
        if not path.exists():
            QMessageBox.critical(self, "错误", f"文件不存在：{path}")
            return

        self._preview_text.clear()
        self._preview_text.append(f"正在解析 {format_type} 文件：{path.name}...")
        self.repaint()

        try:
            # JSON 特殊处理：若为 load_form_data 格式（本程序保存的），直接使用
            if format_type == "JSON" and path.suffix.lower() == ".json":
                try:
                    import json
                    with open(path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    if isinstance(data, dict) and "sections" in data:
                        secs = data.get("sections") or {}
                        if isinstance(secs, dict) and any(k.startswith("section") for k in secs):
                            self._parsed_data = {"success": True, "load_form_data": data}
                            self._preview_text.clear()
                            self._preview_text.append("✓ 识别为本程序保存的 MSDS 数据格式\n\n")
                            self._preview_text.append(f"产品名称：{data.get('productName', '')}\n")
                            self._preview_text.append(f"版本：{data.get('version', '')}\n")
                            self._preview_text.append("点击「应用到表单」可直接加载。")
                            return
                except Exception:
                    pass

            # 优先使用 parse_msds_file（返回 MSDSParseResult）
            if MSDS_PARSER_AVAILABLE and parse_msds_file:
                result = parse_msds_file(path)
                if result and (result.sections or result.product_name or result.cas_numbers or result.ingredients):
                    self._parsed_data = {
                        "success": True,
                        "message": result.message or "解析成功",
                        "msds_result": result,
                        "form_data": {},
                        "raw_text": result.raw_text or "",
                    }
                    self._display_msds_result(result)
                    return
                # 若 parse_msds_file 未成功，尝试 parse_uploaded_file

            # 回退到 parse_uploaded_file
            if parse_uploaded_file:
                file_result = parse_uploaded_file(path)
                self._parsed_data = file_result
                if file_result.get("success"):
                    meta = file_result.get("meta", {})
                    sections = meta.get("sections", {})
                    form_data = file_result.get("form_data", {})
                    if format_type == "PDF" and (form_data or meta.get("ingredients") or meta.get("oel_rows") or sections):
                        try:
                            from .import_preview_dialog import ImportPreviewDialog
                            if ImportPreviewDialog:
                                _log.debug(
                                    "ImportPreview _parse_and_preview_file: meta ingredients=%d oel_rows=%d",
                                    len(meta.get("ingredients") or []),
                                    len(meta.get("oel_rows") or []),
                                )
                                preview = ImportPreviewDialog(self._main, self)
                                meta = file_result.get("meta", {})
                                preview.set_data(
                                    form_data,
                                    sections,
                                    raw_text=file_result.get("raw_text", ""),
                                    ingredients=meta.get("ingredients"),
                                    oel_rows=meta.get("oel_rows"),
                                    field_sources=meta.get("field_sources"),
                                )
                                preview.exec()
                                return
                        except Exception:
                            pass
                self._display_parse_result(file_result)
            else:
                QMessageBox.critical(self, "错误", "文件解析模块不可用。")
        except Exception as e:
            import traceback
            err_msg = f"解析失败：{e}\n{traceback.format_exc()}"
            QMessageBox.critical(self, "错误", str(e))
            self._preview_text.append(f"\n✗ {err_msg}")

    def _parse_and_preview_pdf_enhanced(self, file_path: str):
        """使用增强 PDF 导入器解析 PDF；优先尝试 parsers.PDFParser（章节切分+贪婪捕获）"""
        path = Path(file_path)
        if not path.exists():
            QMessageBox.critical(self, "错误", f"文件不存在：{path}")
            return

        # 增强解析器不可用时，直接 fallback 到 parse_msds_file（与 JSON 一致：始终通过 Worker 解析）
        if not ENHANCED_PDF_IMPORTER_AVAILABLE or not import_pdf_enhanced:
            self._preview_text.clear()
            self._preview_text.append("增强 PDF 导入器不可用，尝试通用解析...\n")
            self._parse_and_preview_file(str(path), "PDF")
            return

        self._current_pdf_path = file_path
        self._preview_text.clear()
        self._preview_text.append(f"正在解析 PDF 文件：{path.name}\n")
        self._preview_text.append("=" * 60)
        self.repaint()

        self._pdf_worker = PDFParseWorker(file_path)
        self._pdf_worker.finished.connect(self._on_pdf_finished)
        self._pdf_worker.error.connect(self._on_pdf_error)
        self._pdf_worker.progress.connect(self._on_pdf_progress)
        self._pdf_worker.start()

    def _on_pdf_progress(self, msg: str):
        """PDF 解析进度回调（需在主线程调用）"""
        self._preview_text.append(msg)
        self._preview_text.verticalScrollBar().setValue(self._preview_text.verticalScrollBar().maximum())

    def _on_pdf_finished(self, result):
        """PDF 解析完成；若为 preview_dict 则打开 ImportPreviewDialog，否则尝试 fallback"""
        # 收到 preview_dict（Worker 成功时转换的格式）
        if isinstance(result, dict) and "meta" in result:
            self._parsed_data = result
            if result.get("success"):
                self._preview_text.append(f"\n✓ {result.get('message', '解析成功')}\n")
                meta = result.get("meta", {})
                form_data = result.get("form_data", {})
                sections = meta.get("sections", {})
                self._preview_text.append(f"识别到 {len(sections)} 个章节，{len(form_data)} 个字段\n")
                try:
                    from .import_preview_dialog import ImportPreviewDialog
                    if ImportPreviewDialog:
                        preview = ImportPreviewDialog(self._main, self)
                        preview.set_data(
                            form_data,
                            sections,
                            raw_text=result.get("raw_text", ""),
                            ingredients=meta.get("ingredients"),
                            oel_rows=meta.get("oel_rows"),
                            field_sources=meta.get("field_sources"),
                        )
                        preview.exec()
                except Exception as e:
                    _log.warning("ImportPreviewDialog 打开失败: %s", e)
                    self._preview_text.append(f"\n预览窗口打开失败：{e}\n")
                return
            # preview_dict 但 success=False：尝试 fallback
            file_path = getattr(self, "_current_pdf_path", None)
            raw_text = result.get("raw_text", "") or ""
            if file_path and raw_text and len(raw_text.strip()) >= 50:
                try:
                    from src.msds_parser import MSDSParser
                    parser = MSDSParser()
                    re_parsed = parser.parse_text(raw_text)
                    if re_parsed.sections or re_parsed.product_name or re_parsed.cas_numbers or re_parsed.ingredients:
                        re_parsed.raw_text = raw_text
                        self._preview_text.append("\n✓ 使用 MSDSParser 二次解析成功\n")
                        try:
                            from src.word_parser_with_progress import _msds_result_to_preview_format
                            preview_dict = _msds_result_to_preview_format(re_parsed)
                            self._on_pdf_finished(preview_dict)
                        except Exception:
                            self._display_msds_result(re_parsed)
                        return
                except Exception:
                    pass
            if file_path:
                self._preview_text.append("\n解析结果不完整，尝试备用解析...\n")
                self._try_pdf_fallback(file_path)
            return

        # 增强解析失败或结果为空时 fallback（result 为 EnhancedPDFParseResult）
        if not getattr(result, "success", False) or (not getattr(result, "sections", None) and not getattr(result, "ingredients", None) and not getattr(result, "product_name", None)):
            file_path = getattr(self, "_current_pdf_path", None)
            raw_text = getattr(result, "raw_text", "") or ""
            if file_path and raw_text and len(raw_text.strip()) >= 50:
                try:
                    from src.msds_parser import MSDSParser
                    parser = MSDSParser()
                    re_parsed = parser.parse_text(raw_text)
                    if re_parsed.sections or re_parsed.product_name or re_parsed.cas_numbers or re_parsed.ingredients:
                        re_parsed.raw_text = raw_text
                        self._preview_text.append("\n✓ 使用 MSDSParser 二次解析成功\n")
                        try:
                            from src.word_parser_with_progress import _msds_result_to_preview_format
                            preview_dict = _msds_result_to_preview_format(re_parsed)
                            self._on_pdf_finished(preview_dict)
                        except Exception:
                            self._display_msds_result(re_parsed)
                        return
                except Exception:
                    pass
            if file_path:
                self._preview_text.append("\n增强解析结果不完整，尝试备用解析...\n")
                self._try_pdf_fallback(file_path)
                return
        else:
            # 增强解析成功但 Worker 未转换（异常时），手动转换并打开 ImportPreviewDialog
            try:
                from src.pdf_parser_with_progress import enhanced_pdf_result_to_preview_format
                preview_dict = enhanced_pdf_result_to_preview_format(result)
                if preview_dict.get("success"):
                    self._on_pdf_finished(preview_dict)
                    return
            except Exception:
                pass
        self._display_enhanced_pdf_result(result)

    def _on_pdf_error(self, error_msg: str):
        """PDF 解析错误：尝试 fallback 到 parse_msds_file / parse_uploaded_file"""
        self._preview_text.append(f"\n✗ 增强解析失败，尝试备用解析...\n")
        self.repaint()
        file_path = self._current_pdf_path
        if file_path and Path(file_path).exists():
            self._try_pdf_fallback(file_path)
        else:
            QMessageBox.warning(self, "提示", "PDF 解析失败，无法获取文件路径进行备用解析。")

    def _try_pdf_fallback(self, file_path: str):
        """当增强 PDF 解析失败时，尝试 parse_msds_file 和 parse_uploaded_file"""
        path = Path(file_path)
        self._preview_text.append(f"正在尝试 parse_msds_file...\n")
        self.repaint()
        try:
            if MSDS_PARSER_AVAILABLE and parse_msds_file:
                result = parse_msds_file(path)
                if result and (result.sections or result.product_name or result.cas_numbers or result.ingredients):
                    self._preview_text.append("\n✓ 使用 parse_msds_file 解析成功\n")
                    try:
                        from src.word_parser_with_progress import _msds_result_to_preview_format
                        preview_dict = _msds_result_to_preview_format(result)
                        keyword_form = self._extract_keyword_form_data(result.raw_text or "")
                        if keyword_form:
                            preview_dict["form_data"] = {**preview_dict.get("form_data", {}), **keyword_form}
                        self._parsed_data = preview_dict
                        meta = preview_dict.get("meta", {})
                        form_data = preview_dict.get("form_data", {})
                        sections = meta.get("sections", {})
                        if form_data or meta.get("ingredients") or meta.get("oel_rows") or sections:
                            from .import_preview_dialog import ImportPreviewDialog
                            if ImportPreviewDialog:
                                preview = ImportPreviewDialog(self._main, self)
                                preview.set_data(
                                    form_data,
                                    sections,
                                    raw_text=preview_dict.get("raw_text", ""),
                                    ingredients=meta.get("ingredients"),
                                    oel_rows=meta.get("oel_rows"),
                                    field_sources=meta.get("field_sources"),
                                )
                                preview.exec()
                                return
                    except Exception:
                        pass
                    self._display_msds_result(result)
                    return
        except Exception as e:
            self._preview_text.append(f"  parse_msds_file 失败：{e}\n")
        self._preview_text.append("正在尝试 parse_uploaded_file...\n")
        self.repaint()
        try:
            if parse_uploaded_file:
                file_result = parse_uploaded_file(path)
                raw_text = file_result.get("raw_text", "")
                keyword_form = self._extract_keyword_form_data(raw_text) if raw_text else {}
                if keyword_form:
                    existing = file_result.get("form_data", {})
                    merged = {**existing, **keyword_form}
                    file_result = dict(file_result)
                    file_result["form_data"] = merged
                self._parsed_data = file_result
                if file_result.get("success"):
                    self._preview_text.append("\n✓ 使用 parse_uploaded_file 解析成功\n")
                    meta = file_result.get("meta", {})
                    sections = meta.get("sections", {})
                    form_data = file_result.get("form_data", {})
                    if form_data or meta.get("ingredients") or meta.get("oel_rows") or sections:
                        try:
                            from .import_preview_dialog import ImportPreviewDialog
                            if ImportPreviewDialog:
                                _log.debug(
                                    "ImportPreview _try_pdf_fallback: meta ingredients=%d oel_rows=%d",
                                    len(meta.get("ingredients") or []),
                                    len(meta.get("oel_rows") or []),
                                )
                                preview = ImportPreviewDialog(self._main, self)
                                preview.set_data(
                                    form_data,
                                    sections,
                                    raw_text=file_result.get("raw_text", ""),
                                    ingredients=meta.get("ingredients"),
                                    oel_rows=meta.get("oel_rows"),
                                    field_sources=meta.get("field_sources"),
                                )
                                preview.exec()
                                return
                        except Exception:
                            pass
                self._display_parse_result(file_result)
                if file_result.get("success"):
                    return
        except Exception as e:
            self._preview_text.append(f"  parse_uploaded_file 失败：{e}\n")
        QMessageBox.warning(self, "提示", "PDF 解析失败，已尝试所有备用解析方式。")

    def _extract_keyword_form_data(self, raw_text: str) -> Dict[str, Any]:
        """从 raw_text 使用 keyword_map 遍历提取 form_data"""
        if not raw_text or len((raw_text or "").strip()) < 20:
            return {}
        try:
            from src.keyword_extractor import extract_fields_from_text
            return extract_fields_from_text(raw_text) or {}
        except Exception:
            return {}

    def _display_enhanced_pdf_result(self, result):
        """显示增强 PDF 解析结果"""
        self._preview_text.clear()
        if result.success:
            self._preview_text.append("✓ PDF解析成功！\n\n")
            self._preview_text.append(f"解析信息：{result.message}\n")
            self._preview_text.append(f"使用引擎：{result.engine_used}\n")
            self._preview_text.append(f"页数：{result.page_count}\n")
            if result.used_ocr:
                self._preview_text.append("✓ 已使用OCR识别扫描版PDF\n")
            self._preview_text.append("=" * 60 + "\n\n")

            if result.product_name:
                self._preview_text.append(f"产品名称：{result.product_name}\n\n")
            if result.cas_numbers:
                self._preview_text.append(f"识别到的CAS号（{len(result.cas_numbers)}个）：\n")
                for cas in result.cas_numbers[:10]:
                    self._preview_text.append(f"  • {cas}")
                if len(result.cas_numbers) > 10:
                    self._preview_text.append(f"  ... 还有 {len(result.cas_numbers) - 10} 个\n")
            if result.ingredients:
                self._preview_text.append(f"\n识别到的成分（{len(result.ingredients)}个）：\n")
                for i, ing in enumerate(result.ingredients[:10], 1):
                    parts = []
                    if ing.get("chinese_name"):
                        parts.append(ing["chinese_name"])
                    if ing.get("english_name"):
                        parts.append(f"({ing['english_name']})")
                    if ing.get("cas_number"):
                        parts.append(f"CAS: {ing['cas_number']}")
                    if ing.get("concentration"):
                        parts.append(f"含量: {ing['concentration']}")
                    self._preview_text.append(f"  {i}. " + " ".join(parts))
                if len(result.ingredients) > 10:
                    self._preview_text.append(f"  ... 还有 {len(result.ingredients) - 10} 个成分\n")

            self._preview_text.append(f"\n识别到的部分（共{len(result.sections)}个）：\n")
            for section_num in sorted(result.sections.keys()):
                section_data = result.sections[section_num]
                self._preview_text.append(f"  ✓ {SECTION_NAMES[section_num - 1]}：")
                if isinstance(section_data, dict):
                    fields = section_data.get("fields", {})
                    if fields:
                        names = list(fields.keys())[:5]
                        self._preview_text.append(f"{', '.join(names)}")
                        if len(fields) > 5:
                            self._preview_text.append(f" 等{len(fields)}个字段")
                    else:
                        self._preview_text.append("已识别")
                self._preview_text.append("\n")

            # keyword_map 提取结果
            keyword_form = self._extract_keyword_form_data(result.raw_text or "")
            if keyword_form:
                self._preview_text.append(f"\nkeyword_map 提取结果（共{len(keyword_form)}个字段）：\n")
                for key, value in list(keyword_form.items())[:30]:
                    val_str = str(value).strip()
                    if len(val_str) > 80:
                        val_str = val_str[:80] + "..."
                    self._preview_text.append(f"  {key}: {val_str}")
                if len(keyword_form) > 30:
                    self._preview_text.append(f"  ... 还有 {len(keyword_form) - 30} 个字段\n")

            self._preview_text.append("\n" + "=" * 60)
            self._preview_text.append("提示：点击'应用到表单'按钮将数据填充到MSDS表单中")

            msds_result = self._convert_enhanced_to_msds_result(result)
            self._parsed_data = {
                "success": True,
                "message": result.message,
                "form_data": keyword_form,
                "enhanced_pdf_result": result,
                "msds_result": msds_result,
                "raw_text": result.raw_text or "",
            }
        else:
            self._preview_text.append("✗ PDF解析失败\n\n")
            self._preview_text.append(f"错误信息：{result.message}\n\n")
            self._preview_text.append("建议：\n")
            self._preview_text.append("1. 检查PDF文件是否损坏或加密\n")
            self._preview_text.append("2. 如果是扫描版PDF，请确保已安装 pytesseract 和 Tesseract OCR\n")
            self._preview_text.append("3. 尝试使用其他PDF文件\n")
            self._parsed_data = {
                "success": False,
                "message": result.message,
                "enhanced_pdf_result": result,
                "raw_text": result.raw_text or "",
            }

    def _convert_enhanced_to_msds_result(self, enhanced_result):
        """将增强 PDF 解析结果转换为 MSDSParseResult 格式"""
        if not MSDSParseResult:
            return None
        return MSDSParseResult(
            sections=enhanced_result.sections,
            product_name=enhanced_result.product_name,
            cas_numbers=enhanced_result.cas_numbers,
            ingredients=enhanced_result.ingredients,
            success=enhanced_result.success,
            message=enhanced_result.message,
            raw_text=enhanced_result.raw_text,
        )

    def _display_msds_result(self, msds_result):
        """显示 MSDS 结构化解析结果"""
        self._preview_text.clear()
        self._preview_text.append("✓ MSDS解析成功！\n\n")
        self._preview_text.append(f"解析信息：{msds_result.message}\n\n")
        if msds_result.product_name:
            self._preview_text.append(f"产品名称：{msds_result.product_name}\n")
        if msds_result.cas_numbers:
            self._preview_text.append(f"\n识别到的CAS号：{', '.join(msds_result.cas_numbers)}\n")
        if msds_result.ingredients:
            self._preview_text.append(f"\n识别到的成分（{len(msds_result.ingredients)}个）：\n")
            for i, ing in enumerate(msds_result.ingredients, 1):
                parts = []
                if ing.get("chinese_name"):
                    parts.append(ing["chinese_name"])
                if ing.get("english_name"):
                    parts.append(f"({ing['english_name']})")
                if ing.get("cas_number"):
                    parts.append(f"CAS: {ing['cas_number']}")
                if ing.get("concentration"):
                    parts.append(f"含量: {ing['concentration']}")
                self._preview_text.append(f"  {i}. " + " ".join(parts))
        self._preview_text.append(f"\n识别到的部分（共{len(msds_result.sections)}个）：\n")
        for section_num in sorted(msds_result.sections.keys()):
            section_data = msds_result.sections[section_num]
            self._preview_text.append(f"  {SECTION_NAMES[section_num - 1]}：")
            if isinstance(section_data, dict):
                fields = list(section_data.keys())[:3]
                self._preview_text.append(f"{', '.join(fields)}")
                if len(section_data) > 3:
                    self._preview_text.append(f" 等{len(section_data)}个字段")
            self._preview_text.append("\n")

        # keyword_map 提取结果
        keyword_form = self._parsed_data.get("form_data", {}) if hasattr(self, "_parsed_data") and self._parsed_data else {}
        if keyword_form:
            self._preview_text.append(f"\nkeyword_map 提取结果（共{len(keyword_form)}个字段）：\n")
            for key, value in list(keyword_form.items())[:30]:
                val_str = str(value).strip()
                if len(val_str) > 80:
                    val_str = val_str[:80] + "..."
                self._preview_text.append(f"  {key}: {val_str}")
            if len(keyword_form) > 30:
                self._preview_text.append(f"  ... 还有 {len(keyword_form) - 30} 个字段\n")
        self._preview_text.append("\n提示：点击'应用到表单'按钮将数据填充到MSDS表单中")

    def _display_parse_result(self, result: Dict[str, Any]):
        """显示 parse_uploaded_file 解析结果"""
        self._preview_text.clear()
        if result.get("success"):
            self._preview_text.append("✓ 解析成功！\n\n")
            self._preview_text.append("识别到的字段：\n")
            form_data = result.get("form_data", {})
            for key, value in list(form_data.items())[:20]:
                val_str = str(value)[:100]
                self._preview_text.append(f"  {key}: {val_str}")
            if len(form_data) > 20:
                self._preview_text.append(f"\n... 还有 {len(form_data) - 20} 个字段")
        else:
            self._preview_text.append(f"✗ 解析失败：{result.get('message', '未知错误')}")

    def _batch_import_pdfs(self, file_paths: List[str]):
        """批量导入多个 PDF 文件"""
        if not file_paths:
            return
        self._preview_text.clear()
        self._preview_text.append(f"开始批量导入 {len(file_paths)} 个PDF文件...\n\n")
        results = []
        for i, file_path in enumerate(file_paths, 1):
            self._preview_text.append(f"[{i}/{len(file_paths)}] 正在解析：{Path(file_path).name}")
            self.repaint()
            try:
                if ENHANCED_PDF_IMPORTER_AVAILABLE and import_pdf_enhanced:
                    result = import_pdf_enhanced(file_path, use_ocr=True)
                    if result.success:
                        self._preview_text.append(f"  ✓ 成功：识别到 {len(result.sections)} 个部分")
                        results.append((file_path, result))
                    else:
                        self._preview_text.append(f"  ✗ 失败：{result.message}")
                else:
                    self._preview_text.append("  ⚠ 增强导入器不可用，跳过")
            except Exception as e:
                self._preview_text.append(f"  ✗ 错误：{str(e)}")
            self._preview_text.append("")
        self._preview_text.append(f"\n完成！成功导入 {len(results)}/{len(file_paths)} 个文件")
        if len(results) == 1:
            file_path, result = results[0]
            self._parsed_data = {
                "success": True,
                "message": result.message,
                "enhanced_pdf_result": result,
                "msds_result": self._convert_enhanced_to_msds_result(result),
                "raw_text": result.raw_text or "",
                "file_path": file_path,
            }
            self._display_enhanced_pdf_result(result)
        elif results:
            file_path, result = results[0]
            self._parsed_data = {
                "success": True,
                "message": result.message,
                "enhanced_pdf_result": result,
                "msds_result": self._convert_enhanced_to_msds_result(result),
                "raw_text": result.raw_text or "",
                "file_path": file_path,
            }
            self._display_enhanced_pdf_result(result)
            self._preview_text.append("\n提示：已显示第一个成功结果，点击「应用到表单」可填充到主表单。")

    def _apply_parsed_data(self):
        """将解析的数据应用到表单"""
        if not self._parsed_data:
            QMessageBox.warning(self, "警告", "请先解析文件！")
            return

        # 若为 load_form_data 格式（本程序保存的 JSON），直接加载
        load_data = self._parsed_data.get("load_form_data")
        if load_data:
            self._main.load_form_data(load_data)
            QMessageBox.information(self, "成功", "MSDS 数据已加载到表单！")
            self.accept()
            return

        # 优先使用 keyword_map 提取的 form_data
        form_data = self._parsed_data.get("form_data", {})
        enhanced_result = self._parsed_data.get("enhanced_pdf_result")
        msds_result = self._parsed_data.get("msds_result")

        if form_data:
            # 先补充 ingredients 到成分表（_apply_form_data 会 accept 关闭对话框）
            ingredients = None
            if enhanced_result:
                if 3 in enhanced_result.sections:
                    section3 = enhanced_result.sections[3]
                    fields = section3.get("fields", {}) if isinstance(section3, dict) else {}
                    ingredients = fields.get("ingredients", enhanced_result.ingredients)
                else:
                    ingredients = enhanced_result.ingredients
            elif msds_result:
                ingredients = msds_result.ingredients
            elif self._parsed_data.get("meta"):
                ingredients = self._parsed_data["meta"].get("ingredients")
            if ingredients and self._main._ingredient_manager:
                for ing in ingredients:
                    chinese_name = ing.get("chinese_name", "")
                    english_name = ing.get("english_name", "")
                    cas = ing.get("cas_number", "")
                    concentration = ing.get("concentration", "")
                    if concentration and "%" in concentration:
                        concentration = concentration.replace("%", "").strip()
                    self._main._ingredient_manager.add_ingredient(
                        chinese_name=chinese_name,
                        english_name=english_name,
                        cas_number=cas,
                        concentration=concentration,
                    )
                    if hasattr(self._main, "_add_section3_row"):
                        self._main._add_section3_row(chinese_name, english_name, cas, concentration or "")
            self._apply_form_data(form_data)
            return

        # form_data 为空时，使用增强 PDF 或 MSDS 结构化结果
        if enhanced_result:
            self._apply_enhanced_pdf_data(enhanced_result)
            return

        if msds_result and msds_result.sections:
            self._apply_msds_data(msds_result)
            return

        # 若无 sections，尝试从 raw_text 二次解析
        raw_text = msds_result.raw_text if msds_result else self._parsed_data.get("raw_text", "")
        if raw_text and len(raw_text.strip()) >= 20:
            try:
                from src.msds_parser import MSDSParser
                parser = MSDSParser()
                re_parsed = parser.parse_text(raw_text)
                if re_parsed.sections or re_parsed.product_name or re_parsed.cas_numbers or re_parsed.ingredients:
                    re_parsed.raw_text = raw_text
                    self._apply_msds_data(re_parsed)
                    return
            except Exception:
                pass
            try:
                from src.keyword_extractor import extract_fields_from_text
                form_data = extract_fields_from_text(raw_text)
                if form_data:
                    self._apply_form_data(form_data)
                    return
            except Exception:
                pass

        # 从 msds_result.sections 构建 form_data
        if msds_result:
            for section_num, section_data in msds_result.sections.items():
                if isinstance(section_data, dict):
                    for key, value in section_data.items():
                        if value and key != "ingredients":
                            form_data[f"section_{section_num}_{key}"] = value
            if msds_result.product_name:
                form_data["产品名称"] = msds_result.product_name
            if msds_result.cas_numbers:
                form_data["CAS号"] = ", ".join(msds_result.cas_numbers)

        if not form_data:
            QMessageBox.information(self, "提示", "未识别到有效字段数据")
            return

        self._apply_form_data(form_data)

    def _apply_enhanced_pdf_data(self, enhanced_result):
        """应用增强 PDF 解析结果到表单"""
        applied_count = 0
        main = self._main
        sections = main._sections

        def apply_section(section_num: int, section_data: dict):
            nonlocal applied_count
            idx = section_num - 1
            if idx < 0 or idx >= len(sections):
                return
            # 阶段 2：兼容 {fields: {...}} 与直接 {key: value} 两种格式
            fields = section_data.get("fields", {})
            if not fields and isinstance(section_data, dict):
                fields = {k: v for k, v in section_data.items() if k not in ("raw_content",) and v}
            # content 兜底：若仅有 content，对其二次解析提取字段
            content_val = fields.pop("content", None)
            if content_val and isinstance(content_val, str):
                try:
                    from src.keyword_extractor import extract_fields_from_text
                    ext = extract_fields_from_text(content_val)
                    if ext:
                        fields.update(ext)
                except Exception:
                    pass
            for key, value in fields.items():
                if value and key != "ingredients":
                    main._fill_field_by_label(sections[idx], key, str(value))
                    applied_count += 1

        for sn in sorted(enhanced_result.sections.keys()):
            if 1 <= sn <= 16:
                apply_section(sn, enhanced_result.sections[sn])

        # 第三部分：成分
        if 3 in enhanced_result.sections:
            section3_data = enhanced_result.sections[3]
            fields = section3_data.get("fields", {})
            if not fields and isinstance(section3_data, dict):
                fields = section3_data
            ingredients = fields.get("ingredients", enhanced_result.ingredients)
            if ingredients and main._ingredient_manager:
                for ing in ingredients:
                    chinese_name = ing.get("chinese_name", "")
                    english_name = ing.get("english_name", "")
                    cas = ing.get("cas_number", "")
                    concentration = ing.get("concentration", "")
                    if concentration and "%" in concentration:
                        concentration = concentration.replace("%", "").strip()
                    main._ingredient_manager.add_ingredient(
                        chinese_name=chinese_name,
                        english_name=english_name,
                        cas_number=cas,
                        concentration=concentration,
                    )
                    # 阶段 5：同步到主表单 Section3 显示
                    if hasattr(main, "_add_section3_row"):
                        main._add_section3_row(chinese_name, english_name, cas, concentration or "")
                    applied_count += 1

        QMessageBox.information(self, "成功", f"数据已应用到表单！\n共填充 {applied_count} 个字段")
        self.accept()

    def _apply_msds_data(self, msds_result):
        """应用 MSDS 结构化数据到表单"""
        applied_count = 0
        main = self._main
        sections = main._sections

        for section_num in sorted(msds_result.sections.keys()):
            if section_num < 1 or section_num > 16:
                continue
            idx = section_num - 1
            if idx >= len(sections):
                continue
            section_data = msds_result.sections[section_num]
            if isinstance(section_data, dict):
                for key, value in section_data.items():
                    if value and key != "ingredients":
                        main._fill_field_by_label(sections[idx], key, str(value))
                        applied_count += 1

        if msds_result.ingredients and main._ingredient_manager:
            for ing in msds_result.ingredients:
                chinese = ing.get("chinese_name", "")
                english = ing.get("english_name", "")
                cas = ing.get("cas_number", "")
                concentration = ing.get("concentration", "")
                if cas or chinese or english:
                    main._ingredient_manager.add_ingredient(
                        chinese_name=chinese,
                        english_name=english,
                        cas_number=cas,
                        concentration=concentration,
                    )
                    # 阶段 5：同步到主表单 Section3 显示
                    if hasattr(main, "_add_section3_row"):
                        main._add_section3_row(chinese, english, cas, concentration or "")
                    applied_count += 1

        QMessageBox.information(self, "成功", f"数据已应用到表单！\n共填充 {applied_count} 个字段")
        self.accept()

    def _apply_form_data(self, form_data: Dict[str, Any]):
        """从 form_data 按字段名映射到对应部分（复用主窗口智能映射）"""
        main = self._main
        applied_count = main.apply_form_data_to_sections(form_data)
        QMessageBox.information(self, "成功", f"数据已应用到表单！\n共填充 {applied_count} 个字段")
        self.accept()
