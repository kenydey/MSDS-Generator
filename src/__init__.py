# MSDS 文件管理与解析

from .word_exporter import export_to_word, export_msds_to_word
from .export_utils import export_form_data_to_word, export_text_to_word
from .ingredient_manager import IngredientManager
from .chemical_data import fetch_chemical_data
from .ghs_classifier import classify_hazard

try:
    from .chemical_data_retriever import ChemicalDataRetriever, ChemicalData, get_retriever
    CHEMICAL_RETRIEVER_AVAILABLE = True
except ImportError:
    ChemicalDataRetriever = ChemicalData = get_retriever = None
    CHEMICAL_RETRIEVER_AVAILABLE = False

try:
    from .ghs_auto_classifier import GHSAutoClassifier, GHSClassification, format_classification_for_msds
    GHS_AUTO_CLASSIFIER_AVAILABLE = True
except ImportError:
    GHSAutoClassifier = GHSClassification = format_classification_for_msds = None
    GHS_AUTO_CLASSIFIER_AVAILABLE = False

try:
    from .msds_parser import MSDSParser, parse_msds_file, MSDSParseResult
    MSDS_PARSER_AVAILABLE = True
except ImportError:
    MSDSParser = parse_msds_file = MSDSParseResult = None
    MSDS_PARSER_AVAILABLE = False

try:
    from .msds_auto_retrieve import retrieve_for_msds, retrieve_batch_for_msds, FIELD_MAPPING
    MSDS_AUTO_RETRIEVE_AVAILABLE = True
except ImportError:
    retrieve_for_msds = retrieve_batch_for_msds = None
    FIELD_MAPPING = {}
    MSDS_AUTO_RETRIEVE_AVAILABLE = False

try:
    from .sds_parser_adapter import (
        extract_pdf_text,
        extract_pdf_text_with_ocr,
        parse_sds_pdf,
        ocr_pdf_images,
    )
    SDS_PARSER_ADAPTER_AVAILABLE = True
except ImportError:
    extract_pdf_text = extract_pdf_text_with_ocr = parse_sds_pdf = ocr_pdf_images = None
    SDS_PARSER_ADAPTER_AVAILABLE = False

try:
    from .word_msds_adapter import (
        extract_word_text,
        parse_word_msds,
    )
    WORD_MSDS_ADAPTER_AVAILABLE = True
except ImportError:
    extract_word_text = parse_word_msds = None
    WORD_MSDS_ADAPTER_AVAILABLE = False

try:
    from .json_msds_adapter import (
        parse_json_msds,
        map_json_to_msds_sections,
        extract_ingredients_from_json,
        normalize_cas_number,
        normalize_concentration,
        flatten_json,
    )
    JSON_MSDS_ADAPTER_AVAILABLE = True
except ImportError:
    parse_json_msds = map_json_to_msds_sections = extract_ingredients_from_json = None
    normalize_cas_number = normalize_concentration = flatten_json = None
    JSON_MSDS_ADAPTER_AVAILABLE = False

# 延迟导入 PDF 生成器（使用三层降级策略：ReportLab → pdfkit → FPDF）
try:
    from .pdf_generator import generate_msds_pdf
    PDF_AVAILABLE = True
except ImportError:
    PDF_AVAILABLE = False
    generate_msds_pdf = None

__all__ = [
    "export_to_word",
    "export_msds_to_word",
    "export_form_data_to_word",
    "export_text_to_word",
    "IngredientManager",
    "fetch_chemical_data",
    "classify_hazard",
    "ChemicalDataRetriever",
    "ChemicalData",
    "get_retriever",
    "GHSAutoClassifier",
    "GHSClassification",
    "format_classification_for_msds",
    "MSDSParser",
    "parse_msds_file",
    "MSDSParseResult",
    "generate_msds_pdf",
    "PDF_AVAILABLE",
    "CHEMICAL_RETRIEVER_AVAILABLE",
    "GHS_AUTO_CLASSIFIER_AVAILABLE",
    "MSDS_PARSER_AVAILABLE",
    "retrieve_for_msds",
    "retrieve_batch_for_msds",
    "FIELD_MAPPING",
    "MSDS_AUTO_RETRIEVE_AVAILABLE",
    "extract_pdf_text",
    "extract_pdf_text_with_ocr",
    "parse_sds_pdf",
    "ocr_pdf_images",
    "SDS_PARSER_ADAPTER_AVAILABLE",
    "extract_word_text",
    "parse_word_msds",
    "WORD_MSDS_ADAPTER_AVAILABLE",
    "parse_json_msds",
    "map_json_to_msds_sections",
    "extract_ingredients_from_json",
    "normalize_cas_number",
    "normalize_concentration",
    "flatten_json",
    "JSON_MSDS_ADAPTER_AVAILABLE",
]
