# -*- coding: utf-8 -*-
"""
H/P语句结构化解析模块
精确提取和结构化H/P代码及其描述，支持验证和分类
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Set, Tuple
from dataclasses import dataclass, field


@dataclass
class HStatement:
    """H代码（危险性声明）结构化数据"""
    code: str  # 如 "H302", "H302+H312"
    description: str = ""  # 描述文本
    category: str = ""  # 危害类别：health, physical, environmental
    severity: int = 0  # 严重程度（1-4，数字越大越严重）
    is_valid: bool = True  # 是否有效（格式验证）
    raw_text: str = ""  # 原始文本


@dataclass
class PStatement:
    """P代码（防范声明）结构化数据"""
    code: str  # 如 "P264", "P301+P312"
    description: str = ""  # 描述文本
    category: str = ""  # 防范类别：prevention, response, storage, disposal
    is_valid: bool = True  # 是否有效（格式验证）
    raw_text: str = ""  # 原始文本


class HPStatementParser:
    """H/P语句解析器：提取、验证和结构化"""
    
    # H代码格式：H + 3位数字，可选组合（如H302+H312）
    H_CODE_PATTERN = re.compile(r'\b(H\d{3}(?:\+\d{3})*)\b', re.IGNORECASE)
    
    # P代码格式：P + 3位数字，可选组合（如P301+P312）
    P_CODE_PATTERN = re.compile(r'\b(P\d{3}(?:\+\d{3})*)\b', re.IGNORECASE)
    
    # H代码严重程度映射（根据GHS标准）
    H_SEVERITY_MAP = {
        # 健康危害
        "H300": 1, "H301": 1, "H310": 1, "H311": 1, "H330": 1, "H331": 1, "H340": 1, "H350": 1, "H360": 1,
        "H302": 2, "H312": 2, "H315": 2, "H317": 2, "H319": 2, "H332": 2, "H335": 2, "H336": 2, "H351": 2,
        "H303": 3, "H313": 3, "H316": 3, "H320": 3, "H333": 3, "H334": 3, "H337": 3, "H352": 3,
        "H304": 4, "H314": 4, "H318": 4, "H334": 4, "H335": 4, "H336": 4, "H337": 4,
        # 理化危害
        "H200": 1, "H201": 1, "H202": 1, "H203": 1, "H240": 1, "H241": 1, "H250": 1, "H251": 1, "H260": 1, "H261": 1,
        "H220": 2, "H221": 2, "H222": 2, "H223": 2, "H224": 2, "H225": 2, "H226": 2, "H227": 2, "H228": 2,
        "H229": 3, "H230": 3, "H231": 3, "H232": 3, "H233": 3, "H234": 3, "H235": 3,
        # 环境危害
        "H400": 1, "H410": 1,
        "H401": 2, "H411": 2,
        "H402": 3, "H412": 3,
        "H413": 4,
    }
    
    # H代码类别映射
    H_CATEGORY_MAP = {
        # 健康危害 (H3xx)
        "health": ["H300", "H301", "H302", "H303", "H304", "H310", "H311", "H312", "H313", "H314", "H315", "H316",
                   "H317", "H318", "H319", "H320", "H330", "H331", "H332", "H333", "H334", "H335", "H336", "H337",
                   "H340", "H350", "H351", "H360", "H361", "H362", "H370", "H371", "H372", "H373"],
        # 理化危害 (H2xx)
        "physical": ["H200", "H201", "H202", "H203", "H220", "H221", "H222", "H223", "H224", "H225", "H226", "H227",
                     "H228", "H229", "H230", "H231", "H232", "H233", "H234", "H235", "H240", "H241", "H250", "H251",
                     "H260", "H261", "H270", "H271", "H272", "H280", "H281", "H290"],
        # 环境危害 (H4xx)
        "environmental": ["H400", "H401", "H402", "H410", "H411", "H412", "H413"],
    }
    
    # P代码类别映射（根据P代码编号范围）
    P_CATEGORY_RANGES = {
        "prevention": (200, 299),  # P2xx: 预防措施
        "response": (300, 399),     # P3xx: 事故响应
        "storage": (400, 499),      # P4xx: 安全储存
        "disposal": (500, 599),     # P5xx: 废弃处置
    }
    
    def __init__(self):
        """初始化H/P语句解析器"""
        self._hazard_db = None
        self._precaution_db = None
        self._load_databases()
    
    def _load_databases(self):
        """加载本地H/P代码数据库（如果可用）"""
        try:
            from .hazard_statement_database import HazardStatementDatabase
            self._hazard_db = HazardStatementDatabase()
        except Exception:
            pass
        
        try:
            from .precaution_statement_database import PrecautionStatementDatabase
            self._precaution_db = PrecautionStatementDatabase()
        except Exception:
            pass
    
    def extract_h_statements(
        self,
        content: str,
        include_descriptions: bool = True
    ) -> List[HStatement]:
        """
        提取H代码及其描述
        
        :param content: 文本内容
        :param include_descriptions: 是否包含描述
        :return: H代码列表
        """
        h_statements: List[HStatement] = []
        seen_codes: Set[str] = set()
        
        # 模式1: 提取H代码及其后的描述（如"H302 吞咽有害。"）
        pattern1 = r'\b(H\d{3}(?:\+\d{3})*)\s+([^H\n]+?)(?=\n|H\d{3}|$)'
        matches1 = re.finditer(pattern1, content, re.IGNORECASE | re.MULTILINE)
        
        for match in matches1:
            h_code = match.group(1).upper()
            description = match.group(2).strip() if include_descriptions else ""
            
            # 清理描述
            description = re.sub(r'\s+', ' ', description).strip('，。；：')
            
            if h_code not in seen_codes:
                h_statement = self._create_h_statement(h_code, description, match.group(0))
                if h_statement.is_valid:
                    h_statements.append(h_statement)
                    seen_codes.add(h_code)
        
        # 模式2: 如果模式1没找到，尝试查找单独的H代码
        if not h_statements:
            h_codes = self.H_CODE_PATTERN.findall(content)
            for h_code in h_codes:
                h_code_upper = h_code.upper()
                if h_code_upper not in seen_codes:
                    description = ""
                    if include_descriptions and self._hazard_db:
                        description = self._hazard_db.lookup_description(h_code_upper) or ""
                    
                    h_statement = self._create_h_statement(h_code_upper, description, h_code)
                    if h_statement.is_valid:
                        h_statements.append(h_statement)
                        seen_codes.add(h_code_upper)
        
        # 按严重程度排序（最严重的在前）
        h_statements.sort(key=lambda x: x.severity, reverse=True)
        
        return h_statements
    
    def extract_p_statements(
        self,
        content: str,
        include_descriptions: bool = True
    ) -> List[PStatement]:
        """
        提取P代码及其描述
        
        :param content: 文本内容
        :param include_descriptions: 是否包含描述
        :return: P代码列表
        """
        p_statements: List[PStatement] = []
        seen_codes: Set[str] = set()
        
        # 模式1: 提取P代码及其后的描述（如"P264 作业后彻底清洗。"）
        pattern1 = r'\b(P\d{3}(?:\+\d{3})*)\s+([^P\n]+?)(?=\n|P\d{3}|预防措施|事故响应|安全储存|废弃处置|$)'
        matches1 = re.finditer(pattern1, content, re.IGNORECASE | re.MULTILINE)
        
        for match in matches1:
            p_code = match.group(1).upper()
            description = match.group(2).strip() if include_descriptions else ""
            
            # 清理描述
            description = re.sub(r'\s+', ' ', description).strip('，。；：')
            
            if p_code not in seen_codes:
                p_statement = self._create_p_statement(p_code, description, match.group(0))
                if p_statement.is_valid:
                    p_statements.append(p_statement)
                    seen_codes.add(p_code)
        
        # 模式2: 如果模式1没找到，尝试查找单独的P代码
        if not p_statements:
            p_codes = self.P_CODE_PATTERN.findall(content)
            for p_code in p_codes:
                p_code_upper = p_code.upper()
                if p_code_upper not in seen_codes:
                    description = ""
                    if include_descriptions and self._precaution_db:
                        description = self._precaution_db.lookup_description(p_code_upper) or ""
                    
                    p_statement = self._create_p_statement(p_code_upper, description, p_code)
                    if p_statement.is_valid:
                        p_statements.append(p_statement)
                        seen_codes.add(p_code_upper)
        
        return p_statements
    
    def _create_h_statement(
        self,
        code: str,
        description: str,
        raw_text: str
    ) -> HStatement:
        """
        创建H代码结构化对象
        
        :param code: H代码
        :param description: 描述
        :param raw_text: 原始文本
        :return: HStatement对象
        """
        # 验证代码格式
        is_valid = bool(self.H_CODE_PATTERN.match(code))
        
        # 确定类别
        category = self._classify_h_code(code)
        
        # 确定严重程度（取组合代码中最严重的）
        severity = self._get_h_severity(code)
        
        # 如果没有描述，尝试从数据库获取
        if not description and self._hazard_db:
            description = self._hazard_db.lookup_description(code) or ""
        
        return HStatement(
            code=code.upper(),
            description=description,
            category=category,
            severity=severity,
            is_valid=is_valid,
            raw_text=raw_text
        )
    
    def _create_p_statement(
        self,
        code: str,
        description: str,
        raw_text: str
    ) -> PStatement:
        """
        创建P代码结构化对象
        
        :param code: P代码
        :param description: 描述
        :param raw_text: 原始文本
        :return: PStatement对象
        """
        # 验证代码格式
        is_valid = bool(self.P_CODE_PATTERN.match(code))
        
        # 确定类别
        category = self._classify_p_code(code)
        
        # 如果没有描述，尝试从数据库获取
        if not description and self._precaution_db:
            description = self._precaution_db.lookup_description(code) or ""
        
        return PStatement(
            code=code.upper(),
            description=description,
            category=category,
            is_valid=is_valid,
            raw_text=raw_text
        )
    
    def _classify_h_code(self, code: str) -> str:
        """
        根据H代码分类到危害类别
        
        :param code: H代码（可能包含组合，如"H302+H312"）
        :return: 类别名称
        """
        # 提取所有H代码（处理组合代码）
        h_codes = re.findall(r'H(\d{3})', code.upper())
        
        for h_code_num in h_codes:
            h_code = f"H{h_code_num}"
            
            # 检查每个类别
            for category, codes in self.H_CATEGORY_MAP.items():
                if h_code in codes:
                    return category
        
        # 默认返回健康危害
        return "health"
    
    def _classify_p_code(self, code: str) -> str:
        """
        根据P代码分类到防范类别
        
        :param code: P代码（可能包含组合，如"P301+P312"）
        :return: 类别名称（中文）
        """
        # 提取所有P代码（处理组合代码）
        p_codes = re.findall(r'P(\d{3})', code.upper())
        
        if not p_codes:
            return "预防措施"
        
        # 取第一个P代码的类别（组合代码通常属于同一类别）
        p_num = int(p_codes[0])
        
        for category, (min_val, max_val) in self.P_CATEGORY_RANGES.items():
            if min_val <= p_num <= max_val:
                # 转换为中文
                category_map = {
                    "prevention": "预防措施",
                    "response": "事故响应",
                    "storage": "安全储存",
                    "disposal": "废弃处置",
                }
                return category_map.get(category, "预防措施")
        
        return "预防措施"
    
    def _get_h_severity(self, code: str) -> int:
        """
        获取H代码的严重程度
        
        :param code: H代码（可能包含组合）
        :return: 严重程度（1-4，数字越大越严重）
        """
        # 提取所有H代码
        h_codes = re.findall(r'H(\d{3})', code.upper())
        
        if not h_codes:
            return 0
        
        # 取最严重的
        severities = []
        for h_code_num in h_codes:
            h_code = f"H{h_code_num}"
            severity = self.H_SEVERITY_MAP.get(h_code, 0)
            if severity > 0:
                severities.append(severity)
        
        return max(severities) if severities else 0
    
    def validate_h_code(self, code: str) -> Tuple[bool, Optional[str]]:
        """
        验证H代码格式
        
        :param code: H代码
        :return: (是否有效, 错误信息)
        """
        if not code:
            return False, "H代码为空"
        
        if not self.H_CODE_PATTERN.match(code.upper()):
            return False, f"无效的H代码格式: {code}"
        
        return True, None
    
    def validate_p_code(self, code: str) -> Tuple[bool, Optional[str]]:
        """
        验证P代码格式
        
        :param code: P代码
        :return: (是否有效, 错误信息)
        """
        if not code:
            return False, "P代码为空"
        
        if not self.P_CODE_PATTERN.match(code.upper()):
            return False, f"无效的P代码格式: {code}"
        
        return True, None
    
    def group_h_statements_by_category(
        self,
        h_statements: List[HStatement]
    ) -> Dict[str, List[HStatement]]:
        """
        按危害类别分组H代码
        
        :param h_statements: H代码列表
        :return: 按类别分组的字典
        """
        grouped: Dict[str, List[HStatement]] = {
            "health": [],
            "physical": [],
            "environmental": [],
        }
        
        for h_stmt in h_statements:
            category = h_stmt.category
            if category in grouped:
                grouped[category].append(h_stmt)
        
        return grouped
    
    def group_p_statements_by_category(
        self,
        p_statements: List[PStatement]
    ) -> Dict[str, List[PStatement]]:
        """
        按防范类别分组P代码
        
        :param p_statements: P代码列表
        :return: 按类别分组的字典
        """
        grouped: Dict[str, List[PStatement]] = {
            "预防措施": [],
            "事故响应": [],
            "安全储存": [],
            "废弃处置": [],
        }
        
        for p_stmt in p_statements:
            category = p_stmt.category
            if category in grouped:
                grouped[category].append(p_stmt)
        
        return grouped
    
    def format_h_statements_for_display(
        self,
        h_statements: List[HStatement]
    ) -> str:
        """
        格式化H代码用于显示
        
        :param h_statements: H代码列表
        :return: 格式化的文本
        """
        if not h_statements:
            return ""
        
        lines = []
        for h_stmt in h_statements:
            if h_stmt.description:
                lines.append(f"{h_stmt.code} {h_stmt.description}")
            else:
                lines.append(h_stmt.code)
        
        return "\n".join(lines)
    
    def format_p_statements_for_display(
        self,
        p_statements: List[PStatement]
    ) -> str:
        """
        格式化P代码用于显示（按类别分组）
        
        :param p_statements: P代码列表
        :return: 格式化的文本
        """
        if not p_statements:
            return ""
        
        grouped = self.group_p_statements_by_category(p_statements)
        
        result_parts = []
        for category, stmts in grouped.items():
            if stmts:
                result_parts.append(category)
                for p_stmt in stmts:
                    if p_stmt.description:
                        result_parts.append(f"{p_stmt.code} {p_stmt.description}")
                    else:
                        result_parts.append(p_stmt.code)
                result_parts.append("")  # 空行分隔
        
        return "\n".join(result_parts).strip()
