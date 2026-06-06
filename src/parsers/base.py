# -*- coding: utf-8 -*-
"""解析器基类与通用结果类型"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class ParseResult:
    """解析结果：原始文本、识别出的表单字段、解析元信息"""

    raw_text: str = ""
    form_data: dict[str, Any] = field(default_factory=dict)
    success: bool = True
    message: str = ""
    meta: dict[str, Any] = field(default_factory=dict)

    def merge_form_data(self, other: dict[str, Any]) -> "ParseResult":
        """合并其他表单数据，不覆盖已有非空值"""
        for k, v in other.items():
            if k not in self.form_data or (self.form_data[k] in (None, "")):
                self.form_data[k] = v
        return self


class BaseParser(ABC):
    """文件解析器基类"""

    @property
    @abstractmethod
    def supported_extensions(self) -> list[str]:
        """支持的文件扩展名，如 ['.pdf', '.PDF']"""
        ...

    def accepts(self, path: str | Path) -> bool:
        p = Path(path)
        return p.suffix.lower() in [e.lower() for e in self.supported_extensions]

    @abstractmethod
    def parse(self, path: str | Path) -> ParseResult:
        """解析文件，返回 ParseResult"""
        ...
