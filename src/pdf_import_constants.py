# -*- coding: utf-8 -*-
"""
PDF导入功能常量定义
定义GHS章节映射、字段名称标准化、错误码等常量
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

# ============================================
# GHS 16章节编号和名称映射
# ============================================

GHS_SECTION_NUMBERS = list(range(1, 17))

GHS_SECTION_NAMES_ZH = {
    1: "化学品及企业标识",
    2: "危险性概述",
    3: "组成/成分信息",
    4: "急救措施",
    5: "消防措施",
    6: "泄漏应急处理",
    7: "操作处置与储存",
    8: "接触控制和个体防护",
    9: "理化特性",
    10: "稳定性和反应性",
    11: "毒理学信息",
    12: "生态学信息",
    13: "废弃处置",
    14: "运输信息",
    15: "法规信息",
    16: "其他信息",
}

GHS_SECTION_NAMES_EN = {
    1: "Identification",
    2: "Hazards identification",
    3: "Composition/information on ingredients",
    4: "First aid measures",
    5: "Firefighting measures",
    6: "Accidental release measures",
    7: "Handling and storage",
    8: "Exposure controls/personal protection",
    9: "Physical and chemical properties",
    10: "Stability and reactivity",
    11: "Toxicological information",
    12: "Ecological information",
    13: "Disposal considerations",
    14: "Transport information",
    15: "Regulatory information",
    16: "Other information",
}

# ============================================
# GB/T 16483-2008 附录 A 字段列表（唯一 Schema 源）
# ============================================

NO_DATA_PLACEHOLDER = "无资料"
NOT_APPLICABLE_PLACEHOLDER = "不适用"

SECTION_FIELDS: Dict[int, List[str]] = {
    1: [
        "产品名称", "化学品中文名称", "化学品英文名称", "商品名", "产品代码",
        "公司", "地址", "邮编", "电话", "传真", "Email",
        "应急咨询电话", "推荐用途", "限制用途", "SDS编号",
    ],
    2: [
        "紧急情况概述", "GHS危险性类别", "信号词", "标签要素", "GHS象形图",
        "危险性说明", "防范说明", "分类依据说明",
    ],
    3: ["物质/混合物", "CAS号", "浓度", "成分信息"],
    4: [
        "吸入", "皮肤接触", "眼睛接触", "食入",
        "对保护施救者的忠告", "对医生的特别提示",
    ],
    5: [
        "灭火方法和灭火剂", "特别危险性", "特殊灭火方法",
        "保护消防人员特殊的防护装备",
    ],
    6: [
        "作业人员防护措施、防护装备和应急处置程序",
        "环境保护措施、泄露处置方法",
        "防止发生次生危害的预防措施",
    ],
    7: ["操作处置", "储存"],
    8: [
        "工程控制", "职业接触限值", "生物限值", "监测方法", "个体防护设备",
        "呼吸系统防护", "眼睛防护", "手防护", "皮肤和身体防护",
        "特殊条件下的特殊防护措施",
    ],
    9: [
        "外观", "气味", "pH值", "熔点/凝固点", "沸点/初沸点", "闪点",
        "蒸发速率", "易燃性(固体、液体、气体)", "爆炸上限/下限", "蒸气压",
        "蒸气密度", "相对密度", "溶解性", "辛醇/水分配系数", "自燃温度",
        "分解温度", "黏度", "颗粒特性",
    ],
    10: [
        "稳定性", "危险反应性", "应避免的条件", "不相容的物质", "危险的分解产物",
    ],
    11: [
        "急性毒性", "皮肤刺激或腐蚀", "眼睛刺激或腐蚀", "呼吸或皮肤过敏",
        "生殖细胞突变性", "致癌性", "生殖毒性",
        "特异性靶器官系统毒性一次接触", "特异性靶器官系统毒性反复接触", "吸入危害",
        "DNEL",
    ],
    12: ["生态毒性", "持久性和降解性", "生物累积性", "土壤中的迁移性", "PNEC"],
    13: [
        "废弃处置前应参阅法规", "废弃物的性质", "残余废弃物", "受污染的容器和包装",
    ],
    14: [
        "联合国危险货物编号(UN号)", "联合国运输名称", "联合国危险性分类",
        "包装类别", "包装标志", "包装方法", "海洋污染物(是/否)",
        "IATA包装说明", "IMDG信息", "ADR信息", "运输注意事项",
    ],
    15: ["适用法规"],
    16: ["参考文献", "编写和修订信息", "缩略语和首字母缩写", "免责声明"],
}

# GB/T 17519-2013 建议项（导出校验时不作硬性空项要求）
RECOMMENDED_FIELD_LABELS: frozenset = frozenset({
    "生物限值", "监测方法", "包装方法", "推荐用途", "限制用途", "商品名", "产品代码",
    "DNEL", "PNEC", "ADR信息",
})

# 字段别名：canonical → [旧 label / 变体]
FIELD_ALIAS_GROUPS: Dict[str, List[str]] = {
    "应急咨询电话": ["紧急联络信息", "紧急电话", "应急电话", "紧急联系电话"],
    "pH值": ["pH", "pH 值"],
    "免责声明": ["免责申明", "其他信息"],
    "适用法规": ["法规信息", "标准依据"],
    "联合国危险货物编号(UN号)": ["UN编号", "UN号"],
    "联合国运输名称": ["运输名称"],
    "联合国危险性分类": ["运输危险类别", "运输分类"],
    "包装类别": ["包装组"],
    "海洋污染物(是/否)": ["环境危害与海洋污染物"],
    "熔点/凝固点": ["熔点"],
    "沸点/初沸点": ["沸点"],
    "相对密度": ["密度", "密度(g/cm³)"],
    "闪点": ["闪点(°C)"],
    "蒸气压": ["蒸气压(kPa)"],
    "环境保护措施、泄露处置方法": [
        "泄漏化学品的收容、清除方法及所使用的处置材料",
    ],
}

_CN_PARTS = (
    "一", "二", "三", "四", "五", "六", "七", "八", "九", "十",
    "十一", "十二", "十三", "十四", "十五", "十六",
)

SECTION_GUI_TITLES: List[str] = [
    f"第{_CN_PARTS[i - 1]}部分 {GHS_SECTION_NAMES_ZH[i]}" for i in GHS_SECTION_NUMBERS
]

# 兼容 main_window 等现有引用
SECTION_TITLES = SECTION_GUI_TITLES


def alias_to_canonical_map() -> Dict[str, str]:
    """别名 label → 规范 label。"""
    out: Dict[str, str] = {}
    for canonical, aliases in FIELD_ALIAS_GROUPS.items():
        out[canonical] = canonical
        for alias in aliases:
            out[alias] = canonical
    return out


def labels_for_field_lookup(*labels: str) -> frozenset:
    """给定 canonical 或 alias，返回可用于匹配的 label 集合。"""
    canon_map = alias_to_canonical_map()
    result: set = set()
    for label in labels:
        label = (label or "").strip()
        if not label:
            continue
        result.add(label)
        canonical = canon_map.get(label, label)
        result.add(canonical)
        for alias in FIELD_ALIAS_GROUPS.get(canonical, []):
            result.add(alias)
    return frozenset(result)


def resolve_section_field(items: List[Dict[str, Any]], *labels: str) -> str:
    """在 section items 中按 canonical/alias 查找字段值。"""
    if not items:
        return ""
    lookup = labels_for_field_lookup(*labels)
    for item in items:
        lab = (item.get("label") or "").strip()
        if lab in lookup:
            return str(item.get("value") or "").strip()
    return ""


def is_acceptable_field_value(value: Any) -> bool:
    """16483 4.2：已填内容或「无资料/不适用」视为有效。"""
    s = str(value or "").strip()
    if not s:
        return False
    if s in (NO_DATA_PLACEHOLDER, NOT_APPLICABLE_PLACEHOLDER):
        return True
    return True


def get_export_sections() -> List[Tuple[str, str]]:
    """导出用 16 节 (编号, 标题) 列表。"""
    return [(str(i), GHS_SECTION_NAMES_ZH[i]) for i in GHS_SECTION_NUMBERS]

# ============================================
# GHS 16章节识别模式（中英文，用于 section_splitter 和 enhanced_pdf_importer）
# ============================================

SECTION_PATTERNS_ENHANCED: Dict[int, Dict[str, Any]] = {
    1: {
        "zh": [
            r"第一部分\s*[：:]\s*化学品及企业标识",
            r"第\s*1\s*部分\s*[：:]\s*化学品及企业标识",
            r"1\.\s*化学品及企业标识",
            r"1\s*化学品及企业标识",
        ],
        "en": [
            r"1\.\s*Identification",
            r"1\s*Identification",
            r"Section\s*1[：:]\s*Identification",
            r"Part\s*1[：:]\s*Identification",
            r"IDENTIFICATION",
        ],
        "keywords": ["产品名称", "Product Name", "Chemical Name", "CAS", "公司", "Company"]
    },
    2: {
        "zh": [
            r"第二部分\s*[：:]\s*危险性概述",
            r"第\s*2\s*部分\s*[：:]\s*危险性概述",
            r"2\.\s*危险性概述",
        ],
        "en": [
            r"2\.\s*Hazard.*Identification",
            r"2\s*Hazard.*Identification",
            r"Section\s*2[：:]\s*Hazard",
            r"HAZARD.*IDENTIFICATION",
        ],
        "keywords": ["GHS", "Hazard", "危险性", "Signal Word", "信号词", "H302", "P264"]
    },
    3: {
        "zh": [
            r"第三部分\s*[：:]\s*组成/成分信息",
            r"第三部分\s*[：:]\s*组分/成分信息",
            r"第\s*3\s*部分\s*[：:]\s*组成",
        ],
        "en": [
            r"3\.\s*Composition",
            r"3\s*Composition",
            r"Section\s*3[：:]\s*Composition",
            r"COMPOSITION",
        ],
        "keywords": ["成分", "Ingredient", "CAS", "含量", "Concentration"]
    },
    4: {
        "zh": [r"第四部分\s*[：:]\s*急救措施"],
        "en": [r"4\.\s*First.*Aid", r"FIRST.*AID"],
        "keywords": ["急救", "First Aid", "吸入", "Inhalation"]
    },
    5: {
        "zh": [r"第五部分\s*[：:]\s*消防措施"],
        "en": [r"5\.\s*Fire.*Fighting", r"FIRE.*FIGHTING"],
        "keywords": ["消防", "Fire", "灭火", "Extinguishing"]
    },
    6: {
        "zh": [
            r"第六部分\s*[：:]\s*泄漏应急处理",
            r"第六部分\s*[：:]\s*泄漏应急措施",
        ],
        "en": [r"6\.\s*Accidental.*Release", r"ACCIDENTAL.*RELEASE"],
        "keywords": ["泄漏", "Spill", "泄漏", "Leak"]
    },
    7: {
        "zh": [r"第七部分\s*[：:]\s*操作处置与储存"],
        "en": [r"7\.\s*Handling.*Storage", r"HANDLING.*STORAGE"],
        "keywords": ["储存", "Storage", "操作", "Handling"]
    },
    8: {
        "zh": [r"第八部分\s*[：:]\s*接触控制和个体防护"],
        "en": [r"8\.\s*Exposure.*Controls", r"EXPOSURE.*CONTROLS"],
        "keywords": ["防护", "Protection", "接触", "Exposure"]
    },
    9: {
        "zh": [
            r"第九部分\s*[：:]\s*理化特性",
            r"第九部分\s*[：:]\s*理化性质",
            r"第\s*9\s*部分\s*[：:]\s*理化特性",
            r"第\s*9\s*部分\s*[：:]\s*理化性质",
        ],
        "en": [
            r"9\.\s*Physical.*Chemical",
            r"9\s*Physical.*Chemical",
            r"PHYSICAL.*CHEMICAL",
        ],
        "keywords": ["沸点", "Boiling Point", "熔点", "Melting Point", "密度", "Density", "闪点", "Flash Point"]
    },
    10: {
        "zh": [r"第十部分\s*[：:]\s*稳定性和反应性"],
        "en": [r"10\.\s*Stability.*Reactivity", r"STABILITY.*REACTIVITY"],
        "keywords": ["稳定性", "Stability", "反应性", "Reactivity"]
    },
    11: {
        "zh": [
            r"第十一部分\s*[：:]\s*毒理学信息",
            r"第\s*11\s*部分\s*[：:]\s*毒理学信息",
        ],
        "en": [
            r"11\.\s*Toxicological",
            r"11\s*Toxicological",
            r"TOXICOLOGICAL",
        ],
        "keywords": ["LD50", "LC50", "急性毒性", "Acute Toxicity", "毒性", "Toxicity"]
    },
    12: {
        "zh": [r"第十二部分\s*[：:]\s*生态学信息"],
        "en": [r"12\.\s*Ecological", r"ECOLOGICAL"],
        "keywords": ["生态", "Ecological", "环境", "Environmental"]
    },
    13: {
        "zh": [r"第十三部分\s*[：:]\s*废弃处置"],
        "en": [r"13\.\s*Disposal", r"DISPOSAL"],
        "keywords": ["废弃", "Disposal", "处置", "Waste"]
    },
    14: {
        "zh": [r"第十四部分\s*[：:]\s*运输信息"],
        "en": [r"14\.\s*Transport", r"TRANSPORT"],
        "keywords": ["UN", "运输", "Transport", "包装", "Packing"]
    },
    15: {
        "zh": [r"第十五部分\s*[：:]\s*法规信息"],
        "en": [r"15\.\s*Regulatory", r"REGULATORY"],
        "keywords": ["法规", "Regulatory", "法规", "Regulation"]
    },
    16: {
        "zh": [r"第十六部分\s*[：:]\s*其他信息"],
        "en": [r"16\.\s*Other", r"OTHER"],
        "keywords": ["其他", "Other", "备注", "Remarks"]
    },
}

# ============================================
# 字段名称标准化映射（中英文）
# ============================================

FIELD_NAME_MAPPING: Dict[str, Dict[str, str]] = {
    # Section 1 字段
    "产品名称": {"en": "Product Name", "standard": "产品名称"},
    "Product Name": {"zh": "产品名称", "standard": "产品名称"},
    "Chemical Name": {"zh": "产品名称", "standard": "产品名称"},
    "CAS号": {"en": "CAS Number", "standard": "CAS号"},
    "CAS Number": {"zh": "CAS号", "standard": "CAS号"},
    "分子式": {"en": "Molecular Formula", "standard": "分子式"},
    "Molecular Formula": {"zh": "分子式", "standard": "分子式"},
    "分子量": {"en": "Molecular Weight", "standard": "分子量"},
    "Molecular Weight": {"zh": "分子量", "standard": "分子量"},
    
    # Section 2 字段
    "GHS分类": {"en": "GHS Classification", "standard": "GHS分类"},
    "GHS Classification": {"zh": "GHS分类", "standard": "GHS分类"},
    "信号词": {"en": "Signal Word", "standard": "信号词"},
    "Signal Word": {"zh": "信号词", "standard": "信号词"},
    "危险性说明": {"en": "Hazard Statements", "standard": "危险性说明"},
    "Hazard Statements": {"zh": "危险性说明", "standard": "危险性说明"},
    "防范说明": {"en": "Precautionary Statements", "standard": "防范说明"},
    "Precautionary Statements": {"zh": "防范说明", "standard": "防范说明"},
    
    # Section 3 字段
    "成分": {"en": "Ingredients", "standard": "成分"},
    "Ingredients": {"zh": "成分", "standard": "成分"},
    "含量": {"en": "Concentration", "standard": "含量"},
    "Concentration": {"zh": "含量", "standard": "含量"},
    
    # Section 9 字段
    "沸点": {"en": "Boiling Point", "standard": "沸点"},
    "Boiling Point": {"zh": "沸点", "standard": "沸点"},
    "熔点": {"en": "Melting Point", "standard": "熔点"},
    "Melting Point": {"zh": "熔点", "standard": "熔点"},
    "闪点": {"en": "Flash Point", "standard": "闪点"},
    "Flash Point": {"zh": "闪点", "standard": "闪点"},
    "密度": {"en": "Density", "standard": "密度"},
    "Density": {"zh": "密度", "standard": "密度"},
    
    # Section 11 字段
    "LD50": {"en": "LD50", "standard": "LD50"},
    "LC50": {"en": "LC50", "standard": "LC50"},
    "急性毒性": {"en": "Acute Toxicity", "standard": "急性毒性"},
    "Acute Toxicity": {"zh": "急性毒性", "standard": "急性毒性"},
    
    # Section 14 字段
    "UN编号": {"en": "UN Number", "standard": "UN编号"},
    "UN Number": {"zh": "UN编号", "standard": "UN编号"},
    
    # Section 8 字段
    "工程控制": {"en": "Engineering Controls", "standard": "工程控制"},
    "Engineering Controls": {"zh": "工程控制", "standard": "工程控制"},
    "职业接触限值": {"en": "Occupational Exposure Limits", "standard": "职业接触限值"},
    "Occupational Exposure Limits": {"zh": "职业接触限值", "standard": "职业接触限值"},
    "呼吸系统防护": {"en": "Respiratory Protection", "standard": "呼吸系统防护"},
    "Respiratory Protection": {"zh": "呼吸系统防护", "standard": "呼吸系统防护"},
    "眼睛防护": {"en": "Eye Protection", "standard": "眼睛防护"},
    "Eye Protection": {"zh": "眼睛防护", "standard": "眼睛防护"},
    "手防护": {"en": "Hand Protection", "standard": "手防护"},
    "Hand Protection": {"zh": "手防护", "standard": "手防护"},
    "皮肤和身体防护": {"en": "Skin and Body Protection", "standard": "皮肤和身体防护"},
    "Skin and Body Protection": {"zh": "皮肤和身体防护", "standard": "皮肤和身体防护"},
    "特殊条件下的特殊防护措施": {"en": "Special Protection Measures", "standard": "特殊条件下的特殊防护措施"},
    "Special Protection Measures": {"zh": "特殊条件下的特殊防护措施", "standard": "特殊条件下的特殊防护措施"},
}

# ============================================
# 错误码定义
# ============================================

class ErrorCode:
    """错误码常量"""
    # 文件相关错误 (1000-1999)
    FILE_NOT_FOUND = 1001
    FILE_TOO_LARGE = 1002
    FILE_NOT_PDF = 1003
    FILE_ENCRYPTED = 1004
    FILE_CORRUPTED = 1005
    
    # 文本提取错误 (2000-2999)
    TEXT_EXTRACTION_FAILED = 2001
    TEXT_TOO_SHORT = 2002
    NO_TEXT_EXTRACTED = 2003
    ENCODING_ERROR = 2004
    
    # OCR错误 (3000-3999)
    OCR_NOT_AVAILABLE = 3001
    OCR_FAILED = 3002
    OCR_TIMEOUT = 3003
    OCR_LOW_QUALITY = 3004
    
    # 解析错误 (4000-4999)
    PARSING_FAILED = 4001
    SECTION_NOT_FOUND = 4002
    FIELD_EXTRACTION_FAILED = 4003
    TEMPLATE_DETECTION_FAILED = 4004
    
    # 数据验证错误 (5000-5999)
    INVALID_CAS_NUMBER = 5001
    INVALID_NUMERIC_VALUE = 5002
    INVALID_H_CODE = 5003
    INVALID_P_CODE = 5004
    DATA_INCONSISTENCY = 5005
    
    # 系统错误 (9000-9999)
    DEPENDENCY_MISSING = 9001
    TIMEOUT_ERROR = 9002
    UNKNOWN_ERROR = 9999


ERROR_MESSAGES: Dict[int, str] = {
    ErrorCode.FILE_NOT_FOUND: "文件不存在",
    ErrorCode.FILE_TOO_LARGE: "文件大小超过限制",
    ErrorCode.FILE_NOT_PDF: "不是PDF文件",
    ErrorCode.FILE_ENCRYPTED: "PDF文件已加密，无法解析",
    ErrorCode.FILE_CORRUPTED: "PDF文件损坏",
    ErrorCode.TEXT_EXTRACTION_FAILED: "文本提取失败",
    ErrorCode.TEXT_TOO_SHORT: "提取的文本过短",
    ErrorCode.NO_TEXT_EXTRACTED: "未能提取到文本",
    ErrorCode.ENCODING_ERROR: "字符编码错误",
    ErrorCode.OCR_NOT_AVAILABLE: "OCR功能不可用",
    ErrorCode.OCR_FAILED: "OCR识别失败",
    ErrorCode.OCR_TIMEOUT: "OCR处理超时",
    ErrorCode.OCR_LOW_QUALITY: "OCR识别质量过低",
    ErrorCode.PARSING_FAILED: "解析失败",
    ErrorCode.SECTION_NOT_FOUND: "未找到指定章节",
    ErrorCode.FIELD_EXTRACTION_FAILED: "字段提取失败",
    ErrorCode.TEMPLATE_DETECTION_FAILED: "模板检测失败",
    ErrorCode.INVALID_CAS_NUMBER: "无效的CAS号格式",
    ErrorCode.INVALID_NUMERIC_VALUE: "无效的数值",
    ErrorCode.INVALID_H_CODE: "无效的H代码格式",
    ErrorCode.INVALID_P_CODE: "无效的P代码格式",
    ErrorCode.DATA_INCONSISTENCY: "数据不一致",
    ErrorCode.DEPENDENCY_MISSING: "缺少必要的依赖库",
    ErrorCode.TIMEOUT_ERROR: "操作超时",
    ErrorCode.UNKNOWN_ERROR: "未知错误",
}

# ============================================
# 支持的PDF模板类型
# ============================================

class PDFTemplateType:
    """PDF模板类型"""
    UNKNOWN = "unknown"
    STANDARD_GHS = "standard_ghs"  # 标准GHS格式（16章节）
    ISO_11014 = "iso_11014"  # ISO 11014格式
    CUSTOM_ENTERPRISE = "custom_enterprise"  # 自定义企业模板
    MIXED = "mixed"  # 混合格式


# ============================================
# PDF类型常量
# ============================================

class PDFType:
    """PDF类型"""
    TEXT_BASED = "text_based"  # 文本型PDF
    SCANNED = "scanned"  # 扫描版PDF
    MIXED = "mixed"  # 混合型PDF（部分文本+部分图像）
    ENCRYPTED = "encrypted"  # 加密PDF
    UNKNOWN = "unknown"  # 未知类型


# ============================================
# 文本提取引擎优先级
# ============================================

TEXT_EXTRACTION_ENGINES = [
    "pdfplumber",  # 优先
    "PyMuPDF",  # 备选
    "pdfminer",  # 托底
]

# ============================================
# 解析引擎优先级
# ============================================

PARSING_ENGINES = [
    "sds_parser",  # 优先
    "tungsten_sds",  # 备选
    "custom_rules",  # 托底
]

# ============================================
# 工具函数
# ============================================

def get_standard_field_name(field_name: str, target_lang: str = "zh") -> str:
    """
    获取标准化字段名称
    
    :param field_name: 原始字段名称
    :param target_lang: 目标语言（"zh" 或 "en"）
    :return: 标准化字段名称
    """
    if field_name in FIELD_NAME_MAPPING:
        mapping = FIELD_NAME_MAPPING[field_name]
        if target_lang == "zh" and "zh" in mapping:
            return mapping["zh"]
        elif target_lang == "en" and "en" in mapping:
            return mapping["en"]
        return mapping.get("standard", field_name)
    return field_name


def get_section_name(section_num: int, lang: str = "zh") -> str:
    """
    获取章节名称
    
    :param section_num: 章节编号（1-16）
    :param lang: 语言（"zh" 或 "en"）
    :return: 章节名称
    """
    if lang == "zh":
        return GHS_SECTION_NAMES_ZH.get(section_num, f"第{section_num}部分")
    else:
        return GHS_SECTION_NAMES_EN.get(section_num, f"Section {section_num}")


def get_error_message(error_code: int) -> str:
    """
    获取错误消息
    
    :param error_code: 错误码
    :return: 错误消息
    """
    return ERROR_MESSAGES.get(error_code, ERROR_MESSAGES[ErrorCode.UNKNOWN_ERROR])
