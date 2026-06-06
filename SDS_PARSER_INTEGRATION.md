# SDS Parser 集成说明

## 核心特性

1. **格式自适应**：多引擎 PDF 提取（pdfplumber → PyPDF2 → PyMuPDF → pdfminer.six），自动识别不同格式 MSDS。
2. **双语支持**：中英文 MSDS 标题与字段模式（如 "第一部分"、"Section 1"、"1. Identification"）。
3. **字段智能识别**：16 部分正则 + 关键词映射，提取产品名称、CAS、成分、理化、GHS 等。
4. **化学实体识别**：CAS 号、浓度、中英文名称表格解析。
5. **GHS 自动解析**：提取 H/P 语句（H225、P210 等）、GHS 象形图（GHS02、GHS06 等）。
6. **可选 OCR**：扫描版 PDF 支持（pytesseract + Pillow + PyMuPDF，需安装 Tesseract）。

## 技术实现

### 1. SDS Parser 适配器 (`src/sds_parser_adapter.py`)

- `extract_pdf_text(path)`：多引擎 PDF 文本提取，返回 `(text, page_count, engine)`。
- `extract_pdf_text_with_ocr(path)`：先多引擎提取，若无有效文本则 OCR，返回 `(text, pages, engine, used_ocr)`。
- `parse_sds_pdf(path)`：多引擎 + 可选 OCR 后，调用 `MSDSParser.parse_text`，返回 `MSDSParseResult`。

### 2. PDF 解析器增强 (`src/parsers/pdf_parser.py`)

- 解析 PDF 时优先使用 `sds_parser_adapter.extract_pdf_text_with_ocr`。
- 若无适配器则回退到 pdfplumber → PyPDF2。

### 3. MSDS 解析器增强 (`src/msds_parser.py`)

- 扩展 16 部分标题模式（如 `1. Identification`、`2. Hazard`、`3. Composition` 等）。
- 第二部分增加 GHS/H/P 与象形图提取（`H代码`、`P代码`、`GHS象形图`）。
- `parse_msds_file`：对 **PDF** 走 `parse_sds_pdf`（多引擎 + OCR）；其余格式走 `parse_file` + `MSDSParser.parse_text`。

### 4. 依赖

- **必需**：pdfplumber、PyPDF2（已有）。
- **可选**：PyMuPDF、pdfminer.six、pytesseract、Pillow（见 `requirements.txt`、`dependency_manager.OPTIONAL_PACKAGES`）。  
- OCR 需系统安装 [Tesseract](https://github.com/UB-Mannheim/tesseract/wiki)（Windows）。

## 使用说明

- **从 PDF 导入**：文件管理 → “从PDF文件导入” → 选择 MSDS PDF → 解析预览 → “应用到表单”。  
- PDF 解析自动使用多引擎 + 可选 OCR；解析结果含 16 部分、成分、GHS 等，并填入对应表单字段。

## 与 MSDS 生成程序集成

- “从 PDF 导入” 使用 `parse_msds_file`，PDF 分支调用 `parse_sds_pdf`。
- 解析结果 `MSDSParseResult` 与现有 `_apply_msds_data`、`_display_msds_result` 兼容，无需改动 GUI 逻辑。
