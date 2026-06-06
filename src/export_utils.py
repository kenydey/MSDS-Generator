# -*- coding: utf-8 -*-
"""Word 导出示例与便捷函数"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .word_exporter import export_to_word


def export_form_data_to_word(
    form_data: dict[str, Any],
    output_path: str | Path,
    *,
    file_name: str = "",
    logo_path: str | Path | None = None,
    title: str = "MSDS 数据表",
) -> bool:
    """
    便捷函数：将表单数据导出为带页眉页脚的 Word 文档。

    :param form_data: 表单数据字典
    :param output_path: 输出文件路径
    :param file_name: 页眉显示的文件名（默认使用输出文件名）
    :param logo_path: 页眉右侧 logo 图片路径（可选）
    :param title: 文档标题
    :return: 是否成功
    """
    return export_to_word(
        content=form_data,
        output_path=output_path,
        file_name=file_name,
        logo_path=logo_path,
        title=title,
    )


def export_text_to_word(
    text: str,
    output_path: str | Path,
    *,
    file_name: str = "",
    logo_path: str | Path | None = None,
    title: str = "",
) -> bool:
    """
    便捷函数：将文本内容导出为带页眉页脚的 Word 文档。

    :param text: 文本内容
    :param output_path: 输出文件路径
    :param file_name: 页眉显示的文件名（默认使用输出文件名）
    :param logo_path: 页眉右侧 logo 图片路径（可选）
    :param title: 文档标题（可选）
    :return: 是否成功
    """
    return export_to_word(
        content=text,
        output_path=output_path,
        file_name=file_name,
        logo_path=logo_path,
        title=title,
    )
