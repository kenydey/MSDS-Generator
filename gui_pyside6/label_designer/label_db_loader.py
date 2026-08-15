# -*- coding: utf-8 -*-
"""从标签数据库加载记录到 GHS 标签设计器"""

from __future__ import annotations

from typing import Any, Dict, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from ..main_window import MSDSMainWindow
    from ..label_designer.editor_window import LabelDesignerWindow


def open_label_record_in_editor(
    main_window: Optional["MSDSMainWindow"],
    label_editor: Optional["LabelDesignerWindow"],
    record: Dict[str, Any],
) -> Optional["LabelDesignerWindow"]:
    """将标签库记录加载到已有或新建的标签设计器窗口。"""
    editor = label_editor
    if editor is None and main_window is not None:
        editor = getattr(main_window, "_label_designer_window", None)

    if editor is not None:
        try:
            from shiboken6 import isValid

            if isValid(editor):
                editor.load_label_record(record)
                editor.show()
                editor.raise_()
                editor.activateWindow()
                return editor
        except Exception:
            pass

    if main_window is not None:
        from ..label_designer.editor_window import LabelDesignerWindow

        fd = {}
        if hasattr(main_window, "get_label_designer_form_data"):
            fd = main_window.get_label_designer_form_data() or {}
        editor = LabelDesignerWindow(fd, main_window)
        main_window._label_designer_window = editor
        editor.load_label_record(record)
        editor.show()
        return editor
    return None
